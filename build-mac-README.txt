macOS 版本构建说明
==================

前置条件：需要一台 Mac 电脑（macOS 系统）。

使用方法：

1. 将 build-mac.sh 下载到本地

2. 打开终端（Terminal），进入 build-mac.sh 所在目录

3. 运行以下命令：
   chmod +x build-mac.sh && ./build-mac.sh

4. 脚本会自动完成以下操作：
   - 检测并安装 Node.js（如未安装，会通过 Homebrew 自动安装）
   - 安装 Electron 43.1.0 和 electron-packager
   - 构建 macOS .app 应用
   - 打包为 一键指令-macOS.zip

5. 构建完成后，将生成的 一键指令-macOS.zip 发给其他 Mac 用户，
   他们解压后将 .app 拖到 Applications 文件夹即可使用。

注意事项：
- 首次运行可能需要较长时间下载依赖，请耐心等待
- 如果提示权限问题，可以尝试在命令前加 sudo
- 生成的 .app 文件支持 Intel 和 Apple Silicon（M1/M2/M3）两种架构