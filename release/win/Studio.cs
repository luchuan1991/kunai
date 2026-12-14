using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyProduct("Kunai 科研工作台")]

internal sealed class Studio : Form
{
    private readonly WebView2 web = new WebView2 { Dock = DockStyle.Fill };
    private readonly TextBox address = new TextBox { Width = 252 };
    private readonly Label folder = new Label { AutoEllipsis = true, Dock = DockStyle.Fill,
        TextAlign = ContentAlignment.MiddleLeft };
    private readonly Label status = new Label { AutoSize = true, Anchor = AnchorStyles.Left };
    private readonly Button connect = MakeButton("连接");
    private readonly Button choose = MakeButton("选择工作目录");
    private readonly Button open = MakeButton("打开目录");
    private readonly string stateDir;
    private Uri server;

    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        Application.Run(new Studio(Path.Combine(local, "Kunai", "Studio")));
    }

    private static Button MakeButton(string label)
    {
        return new Button { Text = label, AutoSize = true, Anchor = AnchorStyles.Left,
            FlatStyle = FlatStyle.System, UseVisualStyleBackColor = true };
    }

    internal Studio(string storage)
    {
        stateDir = storage;
        Text = "Kunai 科研工作台";
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = new Font("Microsoft YaHei UI", 9F);
        Size = new Size(1350, 880);
        MinimumSize = new Size(850, 540);
        BackColor = Color.White;
        var bar = new TableLayoutPanel { Dock = DockStyle.Top, AutoSize = true,
            Padding = new Padding(10, 6, 10, 6), ColumnCount = 7, RowCount = 1,
            BackColor = Color.FromArgb(244, 247, 251) };
        for (int i = 0; i < bar.ColumnCount; i++)
            bar.ColumnStyles.Add(i == 4 ? new ColumnStyle(SizeType.Percent, 100)
                                         : new ColumnStyle(SizeType.AutoSize));
        address.Anchor = AnchorStyles.Left;
        address.AccessibleName = "Kunai 服务地址";
        bar.Controls.Add(new Label { Text = "服务地址", Anchor = AnchorStyles.Left, AutoSize = true });
        bar.Controls.Add(address);
        bar.Controls.Add(connect);
        bar.Controls.Add(choose);
        bar.Controls.Add(folder);
        bar.Controls.Add(open);
        bar.Controls.Add(status);
        Controls.Add(web);
        Controls.Add(bar);
        connect.Enabled = choose.Enabled = open.Enabled = false;
        connect.Click += delegate { Connect(); };
        address.KeyDown += delegate(object sender, KeyEventArgs e) {
            if (e.KeyCode == Keys.Enter && connect.Enabled) {
                e.SuppressKeyPress = true;
                Connect();
            }
        };
        choose.Click += delegate { PickFolder(); };
        open.Click += delegate {
            try {
                Process.Start(new ProcessStartInfo(folder.Text) { UseShellExecute = true });
            } catch (Exception ex) { Notify(ex.Message); }
        };
    }

    protected override async void OnShown(EventArgs e)
    {
        base.OnShown(e);
        try {
            Directory.CreateDirectory(stateDir);
            var settings = Path.Combine(stateDir, "workspace.txt");
            var prefs = File.Exists(settings) ? File.ReadAllLines(settings) : new string[0];
            address.Text = prefs.Length > 0 ? prefs[0] :
                Environment.GetEnvironmentVariable("KUNAI_SERVER_URL") ?? "http://127.0.0.1:8000";
            var work = prefs.Length > 1 && Directory.Exists(prefs[1]) ? prefs[1] :
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "Kunai");
            status.Text = "正在启动";
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(stateDir, "WebView"));
            await web.EnsureCoreWebView2Async(env);
            var core = web.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.NavigationStarting += OnNavigation;
            core.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs args) {
                status.Text = args.IsSuccess ? "已连接" : "请检查服务地址";
            };
            core.DownloadStarting += OnDownload;
            choose.Enabled = true;
            if (!SetWorkspace(work)) PickFolder();
            if (connect.Enabled) Connect();
        } catch (WebView2RuntimeNotFoundException) {
            Notify("请安装 Microsoft Edge WebView2 运行时后重新打开 Kunai。");
            Close();
        } catch (Exception ex) {
            Notify("工作台启动失败。\n" + ex.Message);
            Close();
        }
    }

    private void Notify(string message)
    {
        MessageBox.Show(this, message, Text, MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    private void SaveSettings()
    {
        if (server == null || folder.Text.Length == 0) return;
        try {
            string path = Path.Combine(stateDir, "workspace.txt");
            File.WriteAllLines(path, new[] { server.GetLeftPart(UriPartial.Authority), folder.Text });
        } catch (Exception ex) { Notify("本次设置将在退出后失效。\n" + ex.Message); }
    }

    private bool SetWorkspace(string path)
    {
        try {
            var dir = Directory.CreateDirectory(path);
            using (File.Create(Path.Combine(dir.FullName, Path.GetRandomFileName()), 1,
                               FileOptions.DeleteOnClose)) { }
            web.CoreWebView2.Profile.DefaultDownloadFolderPath = dir.FullName;
            folder.Text = dir.FullName;
            open.Enabled = connect.Enabled = true;
            SaveSettings();
            return true;
        } catch (Exception ex) {
            Notify("请选择可写入的工作目录。\n" + ex.Message);
            return false;
        }
    }

    private void PickFolder()
    {
        using (var picker = new FolderBrowserDialog()) {
            picker.Description = "选择 Kunai 工作目录，下载的数据、图表和任务包将保存在这里。";
            picker.SelectedPath = folder.Text;
            if (picker.ShowDialog(this) == DialogResult.OK) SetWorkspace(picker.SelectedPath);
        }
    }

    private void Connect()
    {
        Uri next;
        if (!Uri.TryCreate(address.Text.Trim(), UriKind.Absolute, out next) ||
            !(next.Scheme == "https" || (next.Scheme == "http" && next.IsLoopback)) ||
            next.UserInfo.Length != 0 || next.Query.Length != 0 || next.Fragment.Length != 0) {
            Notify("请输入 Kunai 的 HTTPS 服务地址，或本机地址，例如 http://127.0.0.1:8000");
            address.Focus();
            return;
        }
        server = new Uri(next.GetLeftPart(UriPartial.Authority));
        address.Text = server.GetLeftPart(UriPartial.Authority);
        status.Text = "连接中";
        SaveSettings();
        web.CoreWebView2.Navigate(new Uri(server, "/#/studio").AbsoluteUri);
    }

    private void OnNavigation(object sender, CoreWebView2NavigationStartingEventArgs args)
    {
        Uri target;
        if (!Uri.TryCreate(args.Uri, UriKind.Absolute, out target)) { args.Cancel = true; return; }
        if (server != null && target.GetLeftPart(UriPartial.Authority) == server.GetLeftPart(UriPartial.Authority))
            return;
        args.Cancel = true;
        if (args.IsUserInitiated && (target.Scheme == "https" || target.Scheme == "http"))
            Process.Start(new ProcessStartInfo(target.AbsoluteUri) { UseShellExecute = true });
    }

    private void OnDownload(object sender, CoreWebView2DownloadStartingEventArgs args)
    {
        var download = args.DownloadOperation;
        status.Text = "下载中";
        download.StateChanged += delegate {
            if (download.State == CoreWebView2DownloadState.Completed)
                status.Text = "下载完成";
            if (download.State == CoreWebView2DownloadState.Interrupted)
                status.Text = "下载中断";
        };
    }
}
