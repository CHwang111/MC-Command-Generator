using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("一键指令 安装程序")]
[assembly: AssemblyDescription("一键指令 - Minecraft 命令生成器 Windows 安装程序")]
[assembly: AssemblyProduct("一键指令")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace YjzlInstaller
{
    internal sealed class InstallResult
    {
        public string ExePath;
        public string WorkingDirectory;
        public string ShortcutPath;
    }

    internal sealed class InstallOptions
    {
        public bool Silent;
        public bool NoLaunch;
        public string InstallDir;
        public string ShortcutDir;
        public string LogPath;
    }

    internal static class Logging
    {
        private static string _path;
        private static readonly object Sync = new object();

        public static void Init(string path)
        {
            if (!string.IsNullOrEmpty(path))
            {
                _path = path;
            }
            else
            {
                _path = Path.Combine(Path.GetTempPath(), "YJZL_installer.log");
            }
        }

        public static void Write(string message)
        {
            try
            {
                lock (Sync)
                {
                    if (string.IsNullOrEmpty(_path)) return;
                    File.AppendAllText(_path,
                        DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " " + message + Environment.NewLine,
                        Encoding.UTF8);
                }
            }
            catch
            {
                // Logging must never break the installation.
            }
        }
    }

    internal static class ShortcutHelper
    {
        public static void Create(string lnkPath, string target, string workingDir, string iconPath, string description)
        {
            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null)
            {
                throw new InvalidOperationException("无法创建快捷方式：系统缺少 WScript.Shell 组件。");
            }

            object shell = Activator.CreateInstance(shellType);
            object shortcut = null;
            try
            {
                shortcut = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell,
                    new object[] { lnkPath });
                Type shortcutType = shortcut.GetType();
                shortcutType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, shortcut,
                    new object[] { target });
                shortcutType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, shortcut,
                    new object[] { workingDir });
                if (File.Exists(iconPath))
                {
                    shortcutType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, shortcut,
                        new object[] { iconPath + ",0" });
                }
                shortcutType.InvokeMember("Description", BindingFlags.SetProperty, null, shortcut,
                    new object[] { description });
                shortcutType.InvokeMember("Save", BindingFlags.InvokeMethod, null, shortcut, null);
            }
            finally
            {
                if (shortcut != null) Marshal.FinalReleaseComObject(shortcut);
                if (shell != null) Marshal.FinalReleaseComObject(shell);
            }
        }
    }

    internal static class InstallerEngine
    {
        private const string PayloadResource = "payload.zip";
        private const string IconResource = "app.ico";
        private const string ExeRelative = "yijianzhiling\\yijianzhiling.exe";
        private const string IconRelative = "yijianzhiling\\resources\\app\\assets\\app-icon.ico";
        private const string ShortcutName = "一键指令.lnk";

        public static InstallResult Run(string installDir, string shortcutDir, string logPath,
            Action<long, long, string> report)
        {
            Stopwatch watch = Stopwatch.StartNew();
            Logging.Write("Install start; dir=" + installDir + "; shortcutDir=" + (shortcutDir ?? "(desktop)"));
            Directory.CreateDirectory(installDir);

            string tempZip = null;
            Stream resourceStream = null;
            Stream zipStream = null;
            try
            {
                Assembly assembly = Assembly.GetExecutingAssembly();
                resourceStream = assembly.GetManifestResourceStream(PayloadResource);
                if (resourceStream == null)
                {
                    throw new InvalidOperationException("安装包缺少内嵌的 payload.zip 数据。");
                }

                zipStream = resourceStream;
                if (!resourceStream.CanSeek)
                {
                    tempZip = Path.Combine(Path.GetTempPath(), "yjzl_payload_" + Guid.NewGuid().ToString("N") + ".zip");
                    using (FileStream fs = new FileStream(tempZip, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        resourceStream.CopyTo(fs);
                    }
                    zipStream = new FileStream(tempZip, FileMode.Open, FileAccess.Read, FileShare.Read);
                }

                long totalBytes = 0;
                using (ZipArchive zip = new ZipArchive(zipStream, ZipArchiveMode.Read, false))
                {
                    foreach (ZipArchiveEntry entry in zip.Entries)
                    {
                        if (!string.IsNullOrEmpty(entry.Name))
                        {
                            totalBytes += entry.Length;
                        }
                    }

                    if (report != null) report(0, totalBytes, "正在解压安装文件…");

                    string root = Path.GetFullPath(installDir);
                    if (!root.EndsWith(Path.DirectorySeparatorChar.ToString()))
                    {
                        root += Path.DirectorySeparatorChar;
                    }
                    long doneBytes = 0;
                    long lastReportTicks = 0;
                    byte[] buffer = new byte[256 * 1024];

                    foreach (ZipArchiveEntry entry in zip.Entries)
                    {
                        string relative = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                        if (relative.Length == 0) continue;
                        string destination = Path.GetFullPath(Path.Combine(installDir, relative));
                        if (!destination.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                        {
                            throw new InvalidOperationException("安装包包含非法路径：" + entry.FullName);
                        }

                        if (string.IsNullOrEmpty(entry.Name))
                        {
                            Directory.CreateDirectory(destination);
                            continue;
                        }

                        string parent = Path.GetDirectoryName(destination);
                        if (!string.IsNullOrEmpty(parent)) Directory.CreateDirectory(parent);

                        if (report != null)
                        {
                            long nowTicks = Stopwatch.GetTimestamp();
                            if (nowTicks - lastReportTicks > Stopwatch.Frequency / 20)
                            {
                                lastReportTicks = nowTicks;
                                report(doneBytes, totalBytes, "正在解压：" + entry.FullName);
                            }
                        }

                        using (Stream input = entry.Open())
                        using (FileStream output = new FileStream(destination, FileMode.Create, FileAccess.Write, FileShare.None))
                        {
                            int read;
                            while ((read = input.Read(buffer, 0, buffer.Length)) > 0)
                            {
                                output.Write(buffer, 0, read);
                                doneBytes += read;
                                if (report != null)
                                {
                                    long nowTicks = Stopwatch.GetTimestamp();
                                    if (nowTicks - lastReportTicks > Stopwatch.Frequency / 25)
                                    {
                                        lastReportTicks = nowTicks;
                                        report(doneBytes, totalBytes, null);
                                    }
                                }
                            }
                        }
                    }

                    if (report != null) report(totalBytes, totalBytes, "正在创建桌面快捷方式…");
                }

                string appDir = Path.Combine(installDir, "yijianzhiling");
                string exePath = Path.Combine(installDir, ExeRelative);
                string iconPath = Path.Combine(installDir, IconRelative);
                if (!File.Exists(exePath))
                {
                    throw new InvalidOperationException("解压不完整：未找到 " + exePath);
                }

                string desktop = shortcutDir;
                if (string.IsNullOrEmpty(desktop))
                {
                    desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                }
                Directory.CreateDirectory(desktop);
                string shortcutPath = Path.Combine(desktop, ShortcutName);
                ShortcutHelper.Create(shortcutPath, exePath, appDir, iconPath,
                    "一键指令 - Minecraft 命令生成器 (Java 1.20.1)");
                Logging.Write("Shortcut created: " + shortcutPath);

                if (report != null) report(totalBytes, totalBytes, "安装完成");
                Logging.Write("Install done in " + watch.Elapsed.TotalSeconds.ToString("0.0") + "s; exe=" + exePath);
                InstallResult result = new InstallResult();
                result.ExePath = exePath;
                result.WorkingDirectory = appDir;
                result.ShortcutPath = shortcutPath;
                return result;
            }
            finally
            {
                if (zipStream != null && !ReferenceEquals(zipStream, resourceStream)) zipStream.Dispose();
                if (resourceStream != null) resourceStream.Dispose();
                if (tempZip != null)
                {
                    try { File.Delete(tempZip); } catch { }
                }
            }
        }

        public static Icon LoadAppIcon()
        {
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(IconResource))
                {
                    if (s == null) return null;
                    return new Icon(s);
                }
            }
            catch
            {
                return null;
            }
        }
    }

    internal sealed class InstallerForm : Form
    {
        private readonly InstallOptions _options;
        private readonly Label _titleLabel;
        private readonly Label _subtitleLabel;
        private readonly Label _pathLabel;
        private readonly TextBox _pathBox;
        private readonly Button _browseButton;
        private readonly Label _statusLabel;
        private readonly ProgressBar _progressBar;
        private readonly Button _actionButton;
        private readonly Button _closeButton;
        private InstallResult _result;
        private bool _installing;
        private bool _succeeded;

        public InstallerForm(InstallOptions options)
        {
            _options = options;
            Text = "一键指令 安装程序";
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            MinimizeBox = true;
            ClientSize = new Size(600, 330);
            BackColor = Color.White;
            Font = new Font("Microsoft YaHei UI", 9F, FontStyle.Regular, GraphicsUnit.Point);
            try { Icon icon = InstallerEngine.LoadAppIcon(); if (icon != null) Icon = icon; } catch { }

            _titleLabel = new Label();
            _titleLabel.AutoSize = false;
            _titleLabel.Location = new Point(28, 24);
            _titleLabel.Size = new Size(544, 40);
            _titleLabel.Font = new Font("Microsoft YaHei UI", 18F, FontStyle.Bold, GraphicsUnit.Point);
            _titleLabel.ForeColor = Color.FromArgb(17, 24, 39);
            _titleLabel.Text = "一键指令 · 安装程序";
            Controls.Add(_titleLabel);

            _subtitleLabel = new Label();
            _subtitleLabel.AutoSize = false;
            _subtitleLabel.Location = new Point(30, 72);
            _subtitleLabel.Size = new Size(540, 44);
            _subtitleLabel.ForeColor = Color.FromArgb(75, 85, 99);
            _subtitleLabel.Text = "可自定义解压位置，安装程序会在桌面自动创建快捷方式。\r\n无需安装 Java，无需联网即可使用。";
            Controls.Add(_subtitleLabel);

            _pathLabel = new Label();
            _pathLabel.AutoSize = false;
            _pathLabel.Location = new Point(30, 123);
            _pathLabel.Size = new Size(72, 24);
            _pathLabel.ForeColor = Color.FromArgb(55, 65, 81);
            _pathLabel.Text = "安装位置：";
            Controls.Add(_pathLabel);

            _pathBox = new TextBox();
            _pathBox.Location = new Point(100, 119);
            _pathBox.Size = new Size(300, 26);
            _pathBox.Text = options.InstallDir;
            Controls.Add(_pathBox);

            _browseButton = new Button();
            _browseButton.Location = new Point(408, 118);
            _browseButton.Size = new Size(72, 28);
            _browseButton.Text = "浏览...";
            _browseButton.Click += OnBrowseClick;
            Controls.Add(_browseButton);

            _statusLabel = new Label();
            _statusLabel.AutoSize = false;
            _statusLabel.Location = new Point(30, 160);
            _statusLabel.Size = new Size(540, 24);
            _statusLabel.ForeColor = Color.FromArgb(55, 65, 81);
            _statusLabel.Text = "选择安装位置后点击「开始安装」";
            Controls.Add(_statusLabel);

            _progressBar = new ProgressBar();
            _progressBar.Location = new Point(30, 190);
            _progressBar.Size = new Size(540, 22);
            _progressBar.Minimum = 0;
            _progressBar.Maximum = 100;
            _progressBar.Value = 0;
            Controls.Add(_progressBar);

            _actionButton = new Button();
            _actionButton.Location = new Point(340, 270);
            _actionButton.Size = new Size(112, 36);
            _actionButton.Text = "开始安装";
            _actionButton.Click += OnActionClick;
            Controls.Add(_actionButton);

            _closeButton = new Button();
            _closeButton.Location = new Point(462, 270);
            _closeButton.Size = new Size(108, 36);
            _closeButton.Text = "取消";
            _closeButton.Click += OnCloseClick;
            Controls.Add(_closeButton);

            FormClosing += OnFormClosing;
        }

        private void OnBrowseClick(object sender, EventArgs e)
        {
            using (FolderBrowserDialog dialog = new FolderBrowserDialog())
            {
                dialog.Description = "选择「一键指令」的安装位置";
                dialog.ShowNewFolderButton = true;
                string current = (_pathBox.Text ?? "").Trim();
                try
                {
                    current = Environment.ExpandEnvironmentVariables(current);
                    if (current.Length > 0 && Directory.Exists(current)) dialog.SelectedPath = current;
                    else if (current.Length > 0)
                    {
                        string parent = Path.GetDirectoryName(current);
                        if (!string.IsNullOrEmpty(parent) && Directory.Exists(parent)) dialog.SelectedPath = parent;
                    }
                }
                catch { }
                if (dialog.ShowDialog(this) == DialogResult.OK)
                {
                    _pathBox.Text = dialog.SelectedPath;
                }
            }
        }

        private void OnActionClick(object sender, EventArgs e)
        {
            if (_succeeded)
            {
                LaunchInstalled();
                return;
            }
            if (_installing) return;

            string dir = (_pathBox.Text ?? "").Trim();
            if (dir.Length == 0)
            {
                MessageBox.Show(this, "请输入安装位置。", "一键指令 安装程序",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
                _pathBox.Focus();
                return;
            }
            try
            {
                dir = Path.GetFullPath(Environment.ExpandEnvironmentVariables(dir));
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "安装位置无效：" + ex.Message, "一键指令 安装程序",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
                _pathBox.Focus();
                return;
            }
            if (File.Exists(dir))
            {
                MessageBox.Show(this, "安装位置不能是一个文件，请选择文件夹。", "一键指令 安装程序",
                    MessageBoxButtons.OK, MessageBoxIcon.Warning);
                _pathBox.Focus();
                return;
            }

            _pathBox.Text = dir;
            _options.InstallDir = dir;
            StartInstall();
        }

        private void StartInstall()
        {
            _installing = true;
            _succeeded = false;
            _pathBox.Enabled = false;
            _browseButton.Enabled = false;
            _actionButton.Enabled = false;
            _actionButton.Text = "安装中…";
            _closeButton.Enabled = false;
            _closeButton.Text = "取消";
            _statusLabel.ForeColor = Color.FromArgb(55, 65, 81);
            _statusLabel.Text = "正在准备安装…";
            _progressBar.Value = 0;

            Thread worker = new Thread(delegate()
            {
                try
                {
                    InstallResult result = InstallerEngine.Run(_options.InstallDir, _options.ShortcutDir,
                        _options.LogPath, delegate(long done, long total, string message)
                        {
                            BeginInvoke((MethodInvoker)delegate
                            {
                                UpdateProgress(done, total, message);
                            });
                        });
                    BeginInvoke((MethodInvoker)delegate
                    {
                        _result = result;
                        OnInstallDone();
                    });
                }
                catch (Exception ex)
                {
                    Logging.Write("Install failed: " + ex.ToString());
                    try
                    {
                        BeginInvoke((MethodInvoker)delegate
                        {
                            OnInstallFailed(ex);
                        });
                    }
                    catch { }
                }
            });
            worker.IsBackground = true;
            worker.Start();
        }

        private void UpdateProgress(long done, long total, string message)
        {
            if (!string.IsNullOrEmpty(message)) _statusLabel.Text = message;
            if (total > 0)
            {
                int pct = (int)((done * 100L) / total);
                if (pct < 0) pct = 0;
                if (pct > 100) pct = 100;
                _progressBar.Value = pct;
            }
        }

        private void OnInstallDone()
        {
            _installing = false;
            _succeeded = true;
            _progressBar.Value = 100;
            _statusLabel.ForeColor = Color.FromArgb(5, 122, 85);
            _statusLabel.Text = "安装完成，已创建桌面快捷方式「一键指令」";
            _actionButton.Enabled = true;
            _actionButton.Text = "立即启动";
            _closeButton.Enabled = true;
            _closeButton.Text = "完成";
            _closeButton.Focus();
        }

        private void OnInstallFailed(Exception ex)
        {
            _installing = false;
            _succeeded = false;
            _statusLabel.ForeColor = Color.FromArgb(185, 28, 28);
            _statusLabel.Text = "安装失败：" + ex.Message;
            _pathBox.Enabled = true;
            _browseButton.Enabled = true;
            _actionButton.Enabled = true;
            _actionButton.Text = "重试安装";
            _closeButton.Enabled = true;
            _closeButton.Text = "关闭";
            MessageBox.Show(this,
                "安装失败：\r\n" + ex.Message + "\r\n\r\n可以关闭本窗口后重新运行安装程序。",
                "一键指令 安装程序", MessageBoxButtons.OK, MessageBoxIcon.Error);
        }

        private void LaunchInstalled()
        {
            if (_result == null) return;
            try
            {
                ProcessStartInfo info = new ProcessStartInfo();
                info.FileName = _result.ExePath;
                info.WorkingDirectory = _result.WorkingDirectory;
                info.UseShellExecute = true;
                Process.Start(info);
                Close();
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "启动失败：" + ex.Message, "一键指令 安装程序",
                    MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
        }

        private void OnCloseClick(object sender, EventArgs e)
        {
            Close();
        }

        private void OnFormClosing(object sender, FormClosingEventArgs e)
        {
            if (_installing)
            {
                DialogResult r = MessageBox.Show(this,
                    "正在安装，确定要取消并关闭吗？\r\n未完成的文件可以通过重新运行安装程序修复。",
                    "一键指令 安装程序", MessageBoxButtons.YesNo, MessageBoxIcon.Question);
                if (r != DialogResult.Yes)
                {
                    e.Cancel = true;
                    return;
                }
            }
        }
    }

    internal static class Program
    {
        [STAThread]
        private static int Main(string[] args)
        {
            InstallOptions options = new InstallOptions();
            options.InstallDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "MC-Command-Generator");
            options.ShortcutDir = null;
            options.LogPath = null;

            foreach (string raw in args)
            {
                string arg = raw.Trim();
                if (arg.Equals("/S", StringComparison.OrdinalIgnoreCase)) options.Silent = true;
                else if (arg.Equals("/NOLAUNCH", StringComparison.OrdinalIgnoreCase)) options.NoLaunch = true;
                else if (arg.StartsWith("/DIR=", StringComparison.OrdinalIgnoreCase)) options.InstallDir = arg.Substring(5).Trim('"');
                else if (arg.StartsWith("/SHORTCUTDIR=", StringComparison.OrdinalIgnoreCase)) options.ShortcutDir = arg.Substring(13).Trim('"');
                else if (arg.StartsWith("/LOG=", StringComparison.OrdinalIgnoreCase)) options.LogPath = arg.Substring(5).Trim('"');
            }
            if (string.IsNullOrEmpty(options.InstallDir)) options.InstallDir = "MC-Command-Generator";
            options.InstallDir = Path.GetFullPath(options.InstallDir);
            Logging.Init(options.LogPath);

            if (options.Silent)
            {
                try
                {
                    InstallerEngine.Run(options.InstallDir, options.ShortcutDir, options.LogPath, null);
                    return 0;
                }
                catch (Exception ex)
                {
                    Logging.Write("Silent install failed: " + ex.ToString());
                    return 1;
                }
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new InstallerForm(options));
            return 0;
        }
    }
}
