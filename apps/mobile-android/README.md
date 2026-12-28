# 智游中国安卓壳

把 `apps/client` 的 uni-app H5 产物内嵌到原生 WebView APK 的轻量工程。最终用户安装包在 [release/智游中国-android.apk](../../release/智游中国-android.apk)，手机安装、防火墙与连接步骤见 [docs/08-安卓客户端打包与连接说明.md](../../docs/08-安卓客户端打包与连接说明.md)。

```powershell
# 在项目根目录
npm run build:client
powershell.exe -NoProfile -ExecutionPolicy Bypass -File apps\mobile-android\build.ps1
```

- 入口：`src/com/zhiguo/tour/MainActivity.java`
- 清单/资源：`AndroidManifest.xml`、`res/`
- 构建脚本：`build.ps1`（使用本机 Android SDK + JDK，编译到 `C:\temp\android-build\work` 并输出 `release\智游中国-android.apk`）
- `debug.keystore` 仅用于调试签名，不可用于应用商店发布。

首次打开时填写电脑后端地址（当前默认 `http://10.192.38.116:5000`），之后可在标题栏菜单“服务器设置”修改。电脑端必须保持 `启动智游中国` 和后端运行，手机与电脑需处于同一局域网，并先双击项目根目录的 `允许手机访问.cmd` 放行 Windows 防火墙。
