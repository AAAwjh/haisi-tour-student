<!--
  pages/ai/ai.vue：AI 导游对话页。

  职责：读欢迎语和推荐问题；逐段追加回答；可主动停止生成；串起同一 conversation_id 的多轮。
  请求：GET /api/ai/welcome 走普通 JSON；POST /api/ai/chat 走 SSE（utils/stream.js）。
  扩展：本页只负责展示和流式状态；知识边界与上下文裁剪都在后端提示词层。
-->
<template>
  <view class="ai-page">
    <view v-if="welcomeLoading" class="state-card">
      <text class="state-title">正在叫醒 AI 导游…</text>
      <text class="state-desc">正在读取欢迎语和推荐问题。</text>
    </view>

    <view v-else-if="welcomeError" class="state-card">
      <text class="state-title">AI 导游暂时没有准备好</text>
      <text class="state-desc">{{ welcomeError }}</text>
      <view class="retry-button" @click="loadWelcome">重新加载</view>
    </view>

    <view v-else-if="welcome" class="chat-shell">
      <view class="ai-head">
        <view class="head-top">
          <text class="site-name">{{ welcome.site_name }}</text>
          <text v-if="welcome.spot_name" class="spot-badge">当前景点 · {{ welcome.spot_name }}</text>
        </view>
        <text class="welcome-text">{{ welcome.welcome_text }}</text>
      </view>

      <view v-if="messages.length === 0" class="suggestions">
        <text class="suggest-label">可以这样问</text>
        <view class="suggest-list">
          <view
            v-for="question in welcome.suggested_questions"
            :key="question"
            class="suggest-chip"
            @click="askSuggestion(question)"
          >
            <text>{{ question }}</text>
          </view>
        </view>
      </view>

      <scroll-view class="chat-scroll" scroll-y :scroll-into-view="scrollTarget">
        <view class="chat-body">
          <view
            v-for="(message, index) in messages"
            :id="`msg-${index}`"
            :key="index"
            class="msg-row"
            :class="message.role"
          >
            <view class="bubble" :class="[message.role, { failed: message.failed }]">
              <text class="bubble-text">{{ bubbleText(message) }}</text>
              <view v-if="message.role === 'assistant' && message.toolLabel" class="tool-status">
                <text>{{ message.toolLabel }}</text>
              </view>
              <view
                v-if="message.role === 'assistant' && message.content && !message.streaming"
                class="speak-row"
              >
                <text
                  class="speak-button"
                  :class="{ active: speakingIndex === index, busy: speechLoadingIndex === index }"
                  @click.stop="toggleSpeak(message, index)"
                >
                  {{ speakLabel(index) }}
                </text>
              </view>
            </view>
          </view>
          <view v-if="errorText" class="inline-error">
            <text>{{ errorText }}</text>
          </view>
        </view>
      </scroll-view>

      <view class="composer">
        <textarea
          v-model="input"
          class="question-input"
          :disabled="streaming"
          maxlength="500"
          auto-height
          placeholder="问问关于全国景点的问题"
        />
        <view
          class="voice-button"
          :class="{ recording, disabled: recognizing || streaming }"
          @click="toggleRecording"
        >
          <text>{{ voiceButtonText }}</text>
        </view>
        <view v-if="streaming" class="composer-button stop" @click="stopStreaming">
          <text>停止</text>
        </view>
        <view v-else class="composer-button" :class="{ disabled: !canSend }" @click="sendQuestion()">
          <text>发送</text>
        </view>
      </view>
      <view v-if="speechHint" class="speech-hint">
        <text>{{ speechHint }}</text>
      </view>
      <text class="disclaimer">回答基于景点资料库与工具查询；实时票价、开放时间与商户信息以景区官方公告为准。</text>
    </view>
  </view>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { onLoad, onUnload } from '@dcloudio/uni-app'
import {
  fetchAiWelcome,
  recognizeSpeech,
  streamAiChat,
  synthesizeSpeech,
  synthesizeSpeechForApp
} from '../../api/ai'
import { createPcmRecorder, MAX_RECORD_SECONDS } from '../../utils/recorder'

const MAX_QUESTION = 500
const spotId = ref(null)
const welcome = ref(null)
const welcomeLoading = ref(true)
const welcomeError = ref('')
const messages = ref([])
const input = ref('')
const streaming = ref(false)
const errorText = ref('')
const conversationId = ref('')
const scrollTarget = ref('')
const speechHint = ref('')
const speakingIndex = ref(null)
const speechLoadingIndex = ref(null)
const recording = ref(false)
const recordStarting = ref(false)
const recognizing = ref(false)

let currentTask = null
let streamSeq = 0
let recorder = null
let recordTimer = null
let audioPlayer = null
let speechSeq = 0
let recognitionSeq = 0
let asrController = null

const canSend = computed(() => !!input.value.trim() && !streaming.value)
const voiceButtonText = computed(() => {
  if (recognizing.value) return '识别中…'
  if (recordStarting.value) return '准备录音…'
  if (recording.value) return '停止录音'
  return '语音提问'
})

/**
 * uni-h5 在 fetch 流被 abort 时内部 reader 会留下一个未处理的 AbortError；
 * 这不是业务失败。页面只屏蔽主动停止/离开造成的 AbortError，其他 Promise 异常仍正常暴露。
 */
function ignoreIntentionalAbort(event) {
  const reason = event?.reason
  if (
    reason &&
    (reason.name === 'AbortError' || /aborted/i.test(String(reason.message || '')))
  ) {
    event.preventDefault()
  }
}

function displayText(text) {
  return String(text || '')
    .replace(/\*\*\s*/g, '')
    .replace(/^[ \t]{0,3}#{1,6}[ \t]*/gm, '')
    .replace(/^[ \t]*[-*][ \t]+/gm, '• ')
    .replace(/`{1,3}/g, '')
}

function bubbleText(message) {
  if (message.content) return displayText(message.content)
  if (message.role === 'assistant' && message.toolLabel) return '正在查询景点资料…'
  if (message.role === 'assistant' && message.streaming) return '正在思考…'
  return ''
}

async function loadWelcome() {
  welcomeLoading.value = true
  welcomeError.value = ''
  try {
    welcome.value = await fetchAiWelcome(spotId.value ? { spot_id: spotId.value } : {})
  } catch (err) {
    welcome.value = null
    welcomeError.value = err?.message || '加载失败，请稍后重试'
  } finally {
    welcomeLoading.value = false
  }
}

function scrollToBottom(index) {
  nextTick(() => {
    scrollTarget.value = ''
    nextTick(() => {
      scrollTarget.value = `msg-${index}`
    })
  })
}

function askSuggestion(question) {
  if (streaming.value) return
  sendQuestion(question)
}

function sendQuestion(text) {
  if (streaming.value) return
  const question = (typeof text === 'string' ? text : input.value).trim()
  if (!question) {
    uni.showToast({ title: '请输入问题', icon: 'none' })
    return
  }
  if (question.length > MAX_QUESTION) {
    uni.showToast({ title: `问题最多 ${MAX_QUESTION} 字`, icon: 'none' })
    return
  }

  input.value = ''
  errorText.value = ''
  messages.value.push({ role: 'user', content: question })
  const assistantIndex = messages.value.length
  messages.value.push({
    role: 'assistant',
    content: '',
    streaming: true,
    failed: false,
    toolLabel: ''
  })
  streaming.value = true
  const seq = ++streamSeq
  scrollToBottom(assistantIndex)

  const payload = { question, stream: true }
  if (spotId.value) payload.spot_id = spotId.value
  if (conversationId.value) payload.conversation_id = conversationId.value

  let task = null
  try {
    task = streamAiChat(payload, {
      onEvent(event, data) {
      if (seq !== streamSeq) return
      if (event === 'meta') {
        if (data?.conversation_id) conversationId.value = String(data.conversation_id)
        return
      }
      const target = messages.value[assistantIndex]
      if (!target) return
      if (event === 'tool') {
        const label = data?.label || '查询景点资料'
        if (data?.status === 'call') target.toolLabel = `正在${label}…`
        else if (data?.status === 'done') target.toolLabel = `已完成：${label}`
        else if (data?.status === 'fallback') target.toolLabel = `${label}（模型工具调用不可用）`
        else if (data?.status === 'error') target.toolLabel = `${label}失败`
        else target.toolLabel = label
        scrollToBottom(assistantIndex)
        return
      }
      if (event === 'delta') {
        if (typeof data?.content === 'string') {
          target.content += data.content
          scrollToBottom(assistantIndex)
        }
        return
      }
      if (event === 'done') {
        target.streaming = false
        scrollToBottom(assistantIndex)
        return
      }
      if (event === 'error') {
        target.streaming = false
        target.failed = true
        errorText.value = data?.message || 'AI 暂时无法回答，请稍后重试'
      }
      },
      onError(err) {
      if (seq !== streamSeq) return
      const target = messages.value[assistantIndex]
      if (target) {
        target.content = target.content || `（请求失败：${err?.message || '请稍后重试'}）`
        target.streaming = false
        target.failed = true
      }
      errorText.value = err?.message || '请求失败，请稍后重试'
      },
      onFinish() {
        if (seq !== streamSeq) return
        const target = messages.value[assistantIndex]
        if (target) target.streaming = false
        streaming.value = false
        currentTask = null
        scrollToBottom(assistantIndex)
      }
    }
    )
  } catch {
    const target = messages.value[assistantIndex]
    if (target) {
      target.streaming = false
      target.failed = true
      target.content = target.content || '（请求失败：AI 回答启动失败，请稍后重试）'
    }
    streaming.value = false
    errorText.value = 'AI 回答启动失败，请稍后重试'
    currentTask = null
    return
  }
  currentTask = task
}

function stopStreaming() {
  if (!streaming.value) return
  streamSeq += 1
  if (currentTask && typeof currentTask.abort === 'function') {
    currentTask.abort()
  }
  currentTask = null
  streaming.value = false
  const target = messages.value[messages.value.length - 1]
  if (target && target.role === 'assistant') target.streaming = false
  errorText.value = '已停止生成，保留已收到的内容。'
}

function speakLabel(index) {
  if (speechLoadingIndex.value === index) return '合成中…'
  if (speakingIndex.value === index) return '停止朗读'
  return '朗读'
}

function stopSpeaking() {
  speechSeq += 1
  if (audioPlayer) {
    const player = audioPlayer
    audioPlayer = null
    try {
      if (typeof player.destroy === 'function') {
        if (typeof player.stop === 'function') player.stop()
        player.destroy()
      } else {
        player.onended = null
        player.onerror = null
        player.pause()
        player.currentTime = 0
      }
    } catch (error) {
      // 音频可能已经释放
    }
  }
  speakingIndex.value = null
  speechLoadingIndex.value = null
}

function playNativeSpeech(url, index) {
  return new Promise((resolve, reject) => {
    if (typeof uni === 'undefined' || typeof uni.createInnerAudioContext !== 'function') {
      reject(new Error('当前 App 不支持音频播放，请直接阅读文字回答。'))
      return
    }
    let player = null
    try {
      player = uni.createInnerAudioContext()
    } catch (error) {
      reject(new Error('音频初始化失败，请稍后重试。'))
      return
    }
    let settled = false
    let guardTimer = null
    const settle = (error) => {
      if (settled) return
      settled = true
      if (guardTimer) {
        clearTimeout(guardTimer)
        guardTimer = null
      }
      if (error) reject(error)
      else resolve()
    }
    const playbackFailed = '音频播放失败，请稍后重试或直接阅读文字。'
    player.onPlay(() => {
      if (audioPlayer !== player) {
        settle(new Error('音频播放已取消'))
        return
      }
      speakingIndex.value = index
      settle()
    })
    player.onEnded(() => {
      if (audioPlayer === player) stopSpeaking()
    })
    player.onError(() => {
      if (audioPlayer === player) {
        speechHint.value = playbackFailed
        stopSpeaking()
      }
      settle(new Error(playbackFailed))
    })
    audioPlayer = player
    player.src = url
    guardTimer = setTimeout(() => {
      if (audioPlayer === player) {
        speechHint.value = '音频播放超时，请稍后重试或直接阅读文字。'
        stopSpeaking()
        settle(new Error('音频播放超时，请稍后重试或直接阅读文字。'))
      } else {
        settle(new Error('音频播放已取消'))
      }
    }, 20000)
    try {
      player.play()
    } catch (error) {
      speechHint.value = playbackFailed
      if (audioPlayer === player) stopSpeaking()
      settle(new Error(playbackFailed))
    }
  })
}

async function toggleSpeak(message, index) {
  if (speakingIndex.value === index) {
    stopSpeaking()
    return
  }
  stopSpeaking()
  speechHint.value = ''
  let useAppAudio = false
  // #ifdef APP-PLUS
  useAppAudio = true
  // #endif
  if (!useAppAudio && typeof Audio === 'undefined') {
    speechHint.value = '当前浏览器不支持音频播放，请直接阅读文字回答。'
    return
  }
  const text = displayText(message.content).trim().slice(0, 500)
  if (!text) return
  const seq = speechSeq
  speechLoadingIndex.value = index
  try {
    if (useAppAudio) {
      const res = await synthesizeSpeechForApp(text)
      if (seq !== speechSeq) return
      if (!res?.audio_url) throw new Error('语音合成未返回音频')
      await playNativeSpeech(res.audio_url, index)
    } else {
      const res = await synthesizeSpeech(text)
      if (seq !== speechSeq) return
      if (!res?.audio_base64) throw new Error('语音合成未返回音频')
      const audio = new Audio(`data:${res.mime || 'audio/mpeg'};base64,${res.audio_base64}`)
      audioPlayer = audio
      speakingIndex.value = index
      audio.onended = () => {
        if (audioPlayer === audio) stopSpeaking()
      }
      audio.onerror = () => {
        if (audioPlayer === audio) {
          speechHint.value = '音频播放失败，请稍后重试或直接阅读文字。'
          stopSpeaking()
        }
      }
      await audio.play()
    }
  } catch (err) {
    if (seq === speechSeq) {
      if (audioPlayer) stopSpeaking()
      else {
        speakingIndex.value = null
        speechLoadingIndex.value = null
      }
      if (!speechHint.value) {
        speechHint.value = err?.message || '语音合成失败，请稍后重试'
        uni.showToast({ title: speechHint.value, icon: 'none' })
      }
    }
  } finally {
    if (seq === speechSeq && speechLoadingIndex.value === index) {
      speechLoadingIndex.value = null
    }
  }
}

function clearRecordTimer() {
  if (recordTimer) {
    clearTimeout(recordTimer)
    recordTimer = null
  }
}

async function startRecording() {
  if (recording.value || recordStarting.value || recognizing.value || streaming.value) return
  speechHint.value = ''
  if (!recorder) {
    recorder = createPcmRecorder({
      onLimit: () => {
        if (recording.value) stopRecording(true)
      }
    })
  }
  recordStarting.value = true
  try {
    await recorder.start()
    recording.value = true
    speechHint.value = '正在录音，请清楚说出你的问题；再次点击“停止录音”结束。'
    clearRecordTimer()
    recordTimer = setTimeout(() => {
      if (recording.value) stopRecording(true)
    }, MAX_RECORD_SECONDS * 1000)
  } catch (err) {
    recording.value = false
    if (err?.cancelled) {
      speechHint.value = ''
      return
    }
    speechHint.value = err?.message || '无法开始录音，请检查麦克风权限'
    uni.showToast({ title: speechHint.value, icon: 'none' })
  } finally {
    recordStarting.value = false
  }
}

async function stopRecording(auto = false) {
  if (!recording.value) return
  // 每次结束录音/发起识别都是一个独立会话；页面卸载或新会话会让旧结果整体失效。
  const seq = ++recognitionSeq
  clearRecordTimer()
  recording.value = false
  recognizing.value = true
  speechHint.value = auto ? '录音已达上限，正在结束录音…' : '正在结束录音…'
  let audio = null
  try {
    audio = recorder ? await recorder.stop() : null
  } catch (err) {
    if (seq !== recognitionSeq) return
    recognizing.value = false
    if (err?.cancelled) {
      speechHint.value = ''
      return
    }
    speechHint.value = err?.message || '结束录音失败，请重新录音'
    uni.showToast({ title: speechHint.value, icon: 'none' })
    return
  }
  if (seq !== recognitionSeq) return
  if (!audio || (typeof audio.size === 'number' && audio.size < 320)) {
    recognizing.value = false
    speechHint.value = '录音时间太短，请重新录音。'
    return
  }
  speechHint.value = auto ? '录音已达上限，正在识别…' : '正在识别语音…'
  const controller = new AbortController()
  asrController = controller
  try {
    const res = await recognizeSpeech(audio, { signal: controller.signal })
    // 识别返回时页面已离开（或本次会话已作废）：不回填、不提示、不发问。
    if (seq !== recognitionSeq) return
    const text = String(res?.text || '').trim()
    if (!text) throw new Error('未识别到清晰语音，请改用键盘输入。')
    input.value = text
    speechHint.value = '识别完成，已自动发送。'
    if (!streaming.value) sendQuestion(text)
  } catch (err) {
    if (seq !== recognitionSeq) return
    speechHint.value = err?.message || '语音识别失败，请改用键盘输入'
    uni.showToast({ title: speechHint.value, icon: 'none' })
  } finally {
    if (asrController === controller) asrController = null
    if (seq === recognitionSeq) recognizing.value = false
  }
}

function toggleRecording() {
  if (recognizing.value || recordStarting.value || streaming.value) return
  if (recording.value) {
    stopRecording(false)
  } else {
    startRecording()
  }
}

onLoad((options) => {
  if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
    window.addEventListener('unhandledrejection', ignoreIntentionalAbort)
  }
  const parsed = Number(options?.spot_id)
  spotId.value = Number.isInteger(parsed) && parsed > 0 ? parsed : null
  loadWelcome()
})

onUnload(() => {
  if (typeof window !== 'undefined' && typeof window.removeEventListener === 'function') {
    window.removeEventListener('unhandledrejection', ignoreIntentionalAbort)
  }
  recognitionSeq += 1
  recognizing.value = false
  if (asrController) {
    asrController.abort()
    asrController = null
  }
  streamSeq += 1
  if (currentTask && typeof currentTask.abort === 'function') {
    currentTask.abort()
  }
  currentTask = null
  streaming.value = false
  clearRecordTimer()
  if (recorder) {
    recorder.cancel()
    recorder = null
  }
  recording.value = false
  recordStarting.value = false
  stopSpeaking()
})
</script>

<style scoped>
.ai-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  box-sizing: border-box;
  background: #f7f3ea;
}

.state-card {
  margin: 18px;
  padding: 22px;
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 6px 24px rgba(11, 60, 93, 0.05);
}

.state-title {
  display: block;
  color: #0b3c5d;
  font-size: 16px;
  font-weight: 700;
}

.state-desc {
  display: block;
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
  line-height: 1.6;
}

.retry-button {
  width: fit-content;
  margin-top: 14px;
  padding: 8px 16px;
  border-radius: 10px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 13px;
}

.chat-shell {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.ai-head {
  flex-shrink: 0;
  padding: 18px 18px 16px;
  background: linear-gradient(135deg, #0b3c5d 0%, #125c86 100%);
}

.head-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.site-name {
  color: #ffffff;
  font-family: "Songti SC", "STSong", serif;
  font-size: 21px;
  font-weight: 700;
}

.spot-badge {
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  color: #f7f3ea;
  font-size: 11px;
}

.welcome-text {
  display: block;
  margin-top: 10px;
  color: #e6eef5;
  font-size: 13px;
  line-height: 1.7;
}

.suggestions {
  flex-shrink: 0;
  padding: 12px 14px 0;
}

.suggest-label {
  display: block;
  color: #8a95a3;
  font-size: 12px;
}

.suggest-list {
  display: flex;
  flex-wrap: wrap;
}

.suggest-chip {
  box-sizing: border-box;
  max-width: 100%;
  margin: 8px 8px 0 0;
  padding: 8px 11px;
  border-radius: 12px;
  background: #ffffff;
  color: #0b3c5d;
  font-size: 12px;
  line-height: 1.5;
  box-shadow: 0 4px 16px rgba(11, 60, 93, 0.05);
}

.chat-scroll {
  flex: 1;
  min-height: 0;
}

.chat-body {
  padding: 14px 14px 8px;
}

.msg-row {
  display: flex;
  margin-bottom: 12px;
}

.msg-row.user {
  justify-content: flex-end;
}

.bubble {
  max-width: 84%;
  padding: 10px 12px;
  border-radius: 14px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

.bubble.assistant {
  border-top-left-radius: 4px;
  background: #ffffff;
  color: #334155;
  box-shadow: 0 5px 18px rgba(11, 60, 93, 0.05);
}

.bubble.user {
  border-top-right-radius: 4px;
  background: #0b3c5d;
  color: #ffffff;
}

.bubble.failed {
  border: 1px solid #f3c9a8;
  background: #fff4e8;
  color: #8a4d17;
}

.bubble-text {
  display: block;
  white-space: pre-wrap;
}

.tool-status {
  width: fit-content;
  max-width: 100%;
  margin-top: 8px;
  padding: 4px 8px;
  border-radius: 8px;
  background: #eef5f3;
  color: #2a7b70;
  font-size: 11px;
  line-height: 1.5;
}

.speak-row {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
  padding-top: 7px;
  border-top: 1px solid #f0eee7;
}

.speak-button {
  padding: 3px 10px;
  border-radius: 999px;
  background: #eef2f1;
  color: #0b3c5d;
  font-size: 11px;
  line-height: 1.5;
}

.speak-button.active {
  background: #fff0e8;
  color: #c9563c;
}

.speak-button.busy {
  opacity: 0.6;
}

.inline-error {
  margin: 2px 0 10px;
  padding: 9px 11px;
  border-radius: 10px;
  background: #fff3e8;
  color: #a15c1d;
  font-size: 12px;
  line-height: 1.6;
}

.composer {
  display: flex;
  flex-shrink: 0;
  align-items: flex-end;
  gap: 8px;
  padding: 10px 12px 6px;
  border-top: 1px solid #eee8dc;
  background: #ffffff;
}

.question-input {
  flex: 1;
  min-width: 0;
  min-height: 40px;
  max-height: 92px;
  padding: 9px 12px;
  box-sizing: border-box;
  border-radius: 12px;
  background: #f4f1e9;
  color: #1f2d3d;
  font-size: 14px;
  line-height: 1.5;
}

.voice-button {
  flex-shrink: 0;
  min-width: 72px;
  height: 40px;
  padding: 0 11px;
  box-sizing: border-box;
  border-radius: 12px;
  background: #eef2f1;
  color: #0b3c5d;
  font-size: 12px;
  line-height: 40px;
  text-align: center;
}

.voice-button.recording {
  background: #fff0e8;
  color: #c9563c;
}

.voice-button.disabled {
  opacity: 0.45;
}

.composer-button {
  flex-shrink: 0;
  min-width: 56px;
  height: 40px;
  line-height: 40px;
  padding: 0 14px;
  border-radius: 12px;
  background: #2a9d8f;
  color: #ffffff;
  font-size: 14px;
  text-align: center;
}

.composer-button.stop {
  background: #e76f51;
}

.composer-button.disabled {
  opacity: 0.45;
}

.speech-hint {
  flex-shrink: 0;
  padding: 7px 14px 4px;
  background: #ffffff;
  color: #2a7b70;
  font-size: 11px;
  line-height: 1.55;
}

.disclaimer {
  display: block;
  flex-shrink: 0;
  padding: 0 12px 10px;
  background: #ffffff;
  color: #98a3ae;
  font-size: 11px;
  line-height: 1.5;
  text-align: center;
}
</style>
