#!/bin/bash
# 一键指令 macOS 版本构建脚本
# 在 macOS 上运行此脚本
set -e

echo "=== 一键指令 macOS 构建脚本 ==="

# 检查是否在 macOS 上
if [ "$(uname)" != "Darwin" ]; then
    echo "错误：此脚本必须在 macOS 上运行"
    exit 1
fi

# 检查 Node.js
if ! command -v node &> /dev/null; then
    echo "正在安装 Homebrew..."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
    echo "正在安装 Node.js..."
    brew install node
fi

# 项目目录
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)/yijianzhiling-mac"
rm -rf "$PROJECT_DIR"
mkdir -p "$PROJECT_DIR"

# 复制 HTML 和资源
cp "$(dirname "$0")/mc-cmd-v2.html" "$PROJECT_DIR/index.html"
cp "$(dirname "$0")/assets/app-icon.jpg" "$PROJECT_DIR/assets/" 2>/dev/null || mkdir -p "$PROJECT_DIR/assets" && cp "$(dirname "$0")/assets/app-icon.jpg" "$PROJECT_DIR/assets/"

# 创建 main.js
cat > "$PROJECT_DIR/main.js" << 'MAINEOF'
const { app, BrowserWindow, Menu } = require('electron');
const path = require('path');

Menu.setApplicationMenu(null);

function createWindow() {
  const win = new BrowserWindow({
    width: 1000,
    height: 700,
    minWidth: 800,
    minHeight: 500,
    title: '一键指令',
    icon: path.join(__dirname, 'assets', 'app-icon.jpg'),
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  win.loadFile(path.join(__dirname, 'index.html'));
  win.webContents.setWindowOpenHandler(() => {
    return { action: 'deny' };
  });
}

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
MAINEOF

# 创建 package.json
cat > "$PROJECT_DIR/package.json" << 'PKGEOF'
{
  "name": "yijianzhiling",
  "version": "1.0.0",
  "description": "一键指令 - Minecraft 命令生成器",
  "main": "main.js",
  "scripts": {
    "start": "electron .",
    "build": "electron-packager . 一键指令 --platform=darwin --arch=all --out=dist --overwrite --icon=assets/app-icon.icns"
  },
  "author": "",
  "license": "MIT"
}
PKGEOF

# 安装依赖
cd "$PROJECT_DIR"
echo "正在安装 electron 和 electron-packager..."
npm install --save-dev electron@43.1.0 electron-packager

# 构建 macOS .app
echo "正在构建 macOS 应用..."
npm run build

# 打包为 zip
cd dist
zip -r "../../一键指令-macOS.zip" 一键指令-darwin-*/
cd ../..

echo ""
echo "=== 构建完成！ ==="
echo "macOS 版本: 一键指令-macOS.zip"
echo "将 zip 文件发送给 Mac 用户，解压后将 .app 拖到 Applications 文件夹即可"