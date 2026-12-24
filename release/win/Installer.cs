// Kunai Windows 安装程序：把内嵌的 Kunai 客户端解压到当前用户的 Programs 目录，
// 创建桌面 / 开始菜单快捷方式，并登记到「应用和卸载」。全程不需要管理员权限。
// 用法：kunai-<版本>-win-x64-setup.exe            安装
//       kunai-<版本>-win-x64-setup.exe --uninstall 卸载（由「应用和卸载」调用）
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyProduct("Kunai 科研工作台")]
[assembly: AssemblyTitle("Kunai 科研工作台 安装程序")]

internal static class Setup
{
    internal const string AppName = "Kunai 科研工作台";
    internal const string ExeName = "Kunai.exe";
    internal const string UninstallerName = "Uninstall Kunai.exe";
    internal const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Kunai";

    internal static string InstallDir
    {
        get
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                "Programs", "Kunai");
        }
    }

    internal static string DesktopLink
    {
        get
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                                AppName + ".lnk");
        }
    }

    internal static string StartMenuLink
    {
        get
        {
            return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                                AppName + ".lnk");
        }
    }

    internal static string Version
    {
        get
        {
            try
            {
                using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("version.txt"))
                using (var r = new StreamReader(s))
                    return r.ReadToEnd().Trim();
            }
            catch (Exception) { return ""; }
        }
    }

    [STAThread]
    private static void Main(string[] args)
    {
        bool silent = false, uninstall = false;
        foreach (var arg in args)
        {
            if (arg == "--uninstall") uninstall = true;
            if (arg == "--silent") silent = true;
        }
        if (uninstall) { Uninstaller.Run(silent); return; }
        if (silent)
        {
            try { Install(false); }
            catch (Exception ex)
            {
                try
                {
                    File.WriteAllText(Path.Combine(Path.GetTempPath(), "kunai-setup-error.txt"), ex.ToString());
                }
                catch (Exception) { }
                Environment.ExitCode = 1;
            }
            return;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new InstallerForm());
    }

    /// <summary>解压客户端 → 复制卸载程序 → 建快捷方式 → 登记卸载信息。失败抛异常。</summary>
    internal static void Install(bool launch)
    {
        KillRunning();
        ExtractPayload(InstallDir);
        string exe = Path.Combine(InstallDir, ExeName);
        string uninstaller = Path.Combine(InstallDir, UninstallerName);
        string self = Assembly.GetExecutingAssembly().Location;
        if (!string.Equals(self, uninstaller, StringComparison.OrdinalIgnoreCase))
            File.Copy(self, uninstaller, true);
        CreateShortcut(DesktopLink, exe);
        CreateShortcut(StartMenuLink, exe);
        long bytes = 0;
        foreach (var f in Directory.GetFiles(InstallDir, "*", SearchOption.AllDirectories))
            bytes += new FileInfo(f).Length;
        RegisterUninstall(uninstaller, bytes);
        if (launch)
            Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = InstallDir, UseShellExecute = true });
    }

    internal static void KillRunning()
    {
        foreach (var p in Process.GetProcessesByName("Kunai"))
        {
            try { p.Kill(); p.WaitForExit(3000); } catch (Exception) { }
        }
    }

    internal static void ExtractPayload(string dir)
    {
        Directory.CreateDirectory(dir);
        string root = Path.GetFullPath(dir) + Path.DirectorySeparatorChar;
        var asm = Assembly.GetExecutingAssembly();
        using (var stream = asm.GetManifestResourceStream("payload.zip"))
        {
            if (stream == null) throw new InvalidOperationException("安装包缺少客户端文件。");
            using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
            {
                foreach (var entry in zip.Entries)
                {
                    string name = entry.FullName.Replace('\\', '/');
                    // 构建时 zip 里多包了一层 Kunai/，安装目录里直接放 Kunai.exe
                    if (name.StartsWith("Kunai/", StringComparison.OrdinalIgnoreCase)) name = name.Substring(6);
                    if (name.Length == 0) continue;
                    string target = Path.GetFullPath(Path.Combine(dir, name.Replace('/', Path.DirectorySeparatorChar)));
                    if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("安装包路径异常：" + entry.FullName);
                    if (name.EndsWith("/")) { Directory.CreateDirectory(target); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    using (var input = entry.Open())
                    using (var output = File.Create(target)) input.CopyTo(output);
                }
            }
        }
    }

    internal static void CreateShortcut(string linkPath, string target)
    {
        object shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        object sc = shell.GetType().InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell,
                                                 new object[] { linkPath });
        Type t = sc.GetType();
        t.InvokeMember("TargetPath", BindingFlags.SetProperty, null, sc, new object[] { target });
        t.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, sc,
                       new object[] { Path.GetDirectoryName(target) });
        t.InvokeMember("Description", BindingFlags.SetProperty, null, sc, new object[] { AppName });
        t.InvokeMember("IconLocation", BindingFlags.SetProperty, null, sc, new object[] { target + ",0" });
        t.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
    }

    internal static void RegisterUninstall(string uninstaller, long bytes)
    {
        using (var key = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            key.SetValue("DisplayName", AppName);
            key.SetValue("DisplayVersion", Version);
            key.SetValue("Publisher", "kunai");
            key.SetValue("InstallLocation", InstallDir);
            key.SetValue("DisplayIcon", Path.Combine(InstallDir, ExeName));
            key.SetValue("UninstallString", "\"" + uninstaller + "\" --uninstall");
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            key.SetValue("EstimatedSize", (int)Math.Max(1, bytes / 1024), RegistryValueKind.DWord);
        }
    }
}

internal sealed class InstallerForm : Form
{
    private readonly Button install = new Button();
    private readonly Button cancel = new Button();
    private readonly CheckBox launch = new CheckBox();
    private readonly Label status = new Label();
    private readonly string version = Setup.Version;

    internal InstallerForm()
    {
        Text = "安装 " + Setup.AppName + (version.Length > 0 ? " " + version : "");
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = new Font("Microsoft YaHei UI", 9F);
        ClientSize = new Size(470, 232);
        BackColor = Color.White;

        var title = new Label
        {
            Text = Setup.AppName, Font = new Font("Microsoft YaHei UI", 14F, FontStyle.Bold),
            AutoSize = true, Location = new Point(24, 20)
        };
        var desc = new Label
        {
            Text = "连接到 Kunai 服务的桌面客户端：登录后可使用平台大模型、GPU 与会员权益，"
                 + "购买时用微信扫码支付，支付完成后权益自动发放到当前账号。\r\n\r\n"
                 + "安装位置：" + Setup.InstallDir + "\r\n（仅当前用户，无需管理员权限；会自动创建桌面和开始菜单快捷方式）",
            AutoSize = false, Location = new Point(24, 60), Size = new Size(422, 92)
        };
        launch.Text = "安装完成后启动 " + Setup.AppName;
        launch.Checked = true;
        launch.AutoSize = true;
        launch.Location = new Point(24, 158);
        status.Text = "";
        status.AutoSize = false;
        status.Location = new Point(24, 204);
        status.Size = new Size(422, 22);
        status.ForeColor = Color.FromArgb(90, 98, 110);

        install.Text = "安装";
        install.Location = new Point(258, 194);
        install.Size = new Size(92, 30);
        install.Click += delegate { DoInstall(); };
        cancel.Text = "取消";
        cancel.Location = new Point(356, 194);
        cancel.Size = new Size(90, 30);
        cancel.Click += delegate { Close(); };
        AcceptButton = install;
        CancelButton = cancel;

        Controls.AddRange(new Control[] { title, desc, launch, status, install, cancel });
    }

    private void DoInstall()
    {
        install.Enabled = false;
        cancel.Enabled = false;
        launch.Enabled = false;
        status.Text = "正在安装…";
        Refresh();
        string error = null;
        try
        {
            Setup.Install(launch.Checked);
        }
        catch (Exception ex)
        {
            error = ex.Message;
        }
        if (error != null)
        {
            status.Text = "安装失败";
            MessageBox.Show(this, "安装失败：\n" + error, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
            install.Enabled = cancel.Enabled = launch.Enabled = true;
            return;
        }
        status.Text = "安装完成";
        MessageBox.Show(this, "已安装到：\n" + Setup.InstallDir + "\n\n桌面和开始菜单已创建「" + Setup.AppName + "」快捷方式。",
                        Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
        Close();
    }
}

internal static class Uninstaller
{
    internal static void Run(bool silent)
    {
        try { Setup.KillRunning(); } catch (Exception) { }
        try { if (File.Exists(Setup.DesktopLink)) File.Delete(Setup.DesktopLink); } catch (Exception) { }
        try { if (File.Exists(Setup.StartMenuLink)) File.Delete(Setup.StartMenuLink); } catch (Exception) { }
        try { Registry.CurrentUser.DeleteSubKeyTree(Setup.UninstallKey, false); } catch (Exception) { }
        // 正在运行的卸载程序就在安装目录里，交给 cmd 延迟删除
        try
        {
            var psi = new ProcessStartInfo("cmd.exe",
                "/c timeout /t 2 /nobreak >nul & rmdir /s /q \"" + Setup.InstallDir + "\"")
            { CreateNoWindow = true, UseShellExecute = false, WindowStyle = ProcessWindowStyle.Hidden };
            Process.Start(psi);
        }
        catch (Exception) { }
        if (!silent)
            MessageBox.Show(Setup.AppName + " 已卸载。", Setup.AppName, MessageBoxButtons.OK, MessageBoxIcon.Information);
    }
}
