using System;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// Dedicated visible, InPrivate WebView. Only data from the selected public article is returned.
class ReaderWindow : Form {
    readonly WebView2 view=new WebView2();
    readonly Label message=new Label();
    readonly Button resume=new Button();
    readonly Button skip=new Button();
    readonly StreamWriter output=new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)){AutoFlush=true};
    readonly StreamReader input=new StreamReader(Console.OpenStandardInput(),new UTF8Encoding(false));
    readonly string reader=File.ReadAllText(Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"visible.js"));
    bool pending, manual, reading;
    long serial;
    readonly string profile;
    public ReaderWindow(string dataDir) {
        profile=Path.Combine(dataDir,"阅读窗口");
        Text="拾文  ·  微信文章阅读窗口";
        Size=new Size(890,850);
        MinimumSize=new Size(755,520);
        StartPosition=FormStartPosition.CenterScreen;
        Font=new Font("Microsoft YaHei UI",10);
        var bar=new Panel{Dock=DockStyle.Top,Height=76,BackColor=Color.FromArgb(237,248,244),Padding=new Padding(14,12,14,12)};
        message.TextAlign=ContentAlignment.MiddleLeft;
        message.ForeColor=Color.FromArgb(18,78,66);
        message.Dock=DockStyle.Fill;
        message.Text="正在打开阅读窗口…";
        resume.Text="继续读取";
        skip.Text="跳过本篇";
        foreach(var b in new Button[]{resume,skip}){
            b.Dock=DockStyle.Right;b.Width=100;b.Enabled=false;
            b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;
            b.BackColor=Color.FromArgb(8,121,97);b.ForeColor=Color.White;
        }
        skip.BackColor=bar.BackColor;skip.ForeColor=message.ForeColor;
        bar.Controls.Add(message);bar.Controls.Add(resume);bar.Controls.Add(skip);
        view.Dock=DockStyle.Fill;
        Controls.Add(view);Controls.Add(bar);
        Shown+=Start;
        resume.Click+=async (o,e)=>{await ReadPage(true);};
        skip.Click+=(o,e)=>{if(pending && !reading)Finish("skip");};
        FormClosed+=(o,e)=>{serial++;view.Dispose();};
    }

    static bool Article(string value){
        Uri u;
        return Uri.TryCreate(value,UriKind.Absolute,out u) && u.Scheme=="https" &&
            u.Host=="mp.weixin.qq.com" && u.IsDefaultPort && u.UserInfo=="" &&
            (u.AbsolutePath=="/s" || u.AbsolutePath.StartsWith("/s/") || u.AbsolutePath=="/mp/appmsg/show");
    }

    async void Start(object sender,EventArgs e){
        try{
            view.CreationProperties=new CoreWebView2CreationProperties{UserDataFolder=profile,IsInPrivateModeEnabled=true};
            await view.EnsureCoreWebView2Async(null);
            var core=view.CoreWebView2;
            core.Settings.IsWebMessageEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.IsPasswordAutosaveEnabled=false;
            core.Settings.IsGeneralAutofillEnabled=false;
            core.NewWindowRequested+=(o,n)=>n.Handled=true;
            core.DownloadStarting+=(o,n)=>n.Cancel=true;
            core.PermissionRequested+=(o,n)=>n.State=CoreWebView2PermissionState.Deny;
            core.NavigationStarting+=(o,n)=>{
                Uri u;
                if(!Uri.TryCreate(n.Uri,UriKind.Absolute,out u) || u.Scheme!="https" ||
                    !(u.Host=="mp.weixin.qq.com" || u.Host.EndsWith(".weixin.qq.com") || u.Host=="weixin110.qq.com")){
                    n.Cancel=true;
                }
            };
            core.NavigationCompleted+=async (o,n)=>{
                if(!pending||manual)return;
                long id=serial;
                await Task.Delay(1500);
                if(id==serial && pending && !manual && !IsDisposed){
                    if(!n.IsSuccess || !Article(core.Source))WaitForUser();
                    else await ReadPage(false);
                }
            };
            while(!IsDisposed){
                string line=await Task.Run(()=>input.ReadLine());
                if(line==null||line=="quit")break;
                if(!Article(line)||pending){output.WriteLine("error");break;}
                pending=true;manual=false;serial++;
                message.Text="正在读取公开原文，请保持窗口打开。关闭此窗口可暂停任务。";
                skip.Enabled=true;
                core.Navigate(line);
            }
        } catch(Exception){if(!IsDisposed)output.WriteLine("error");}
        if(!IsDisposed)Close();
    }

    void WaitForUser(){
        if(!pending||IsDisposed)return;
        if(!manual)output.WriteLine("wait");
        manual=true;
        message.Text="暂未读到正文。如需验证，请在本页自行完成。看到完整原文后点“继续读取”。访问受限时请关闭窗口暂停。";
        resume.Enabled=skip.Enabled=true;
    }

    async Task ReadPage(bool user){
        if(!pending||reading||(!user && manual))return;
        reading=true;resume.Enabled=skip.Enabled=false;
        try{
            var core=view.CoreWebView2;
            var before=core.Source;
            if(!Article(before)){WaitForUser();return;}
            string data=await core.ExecuteScriptAsync(reader);
            if(IsDisposed)return;
            if(before!=core.Source||!pending||data==null||!data.StartsWith("{")||data.Length>8000000){
                WaitForUser();return;
            }
            Finish(data);
        }catch(Exception){WaitForUser();}
        finally{reading=false;}
    }

    void Finish(string value){
        pending=false;serial++;
        resume.Enabled=skip.Enabled=false;
        message.Text="正在排版并保存。下一篇会自动打开。";
        output.WriteLine(value);
    }

    [STAThread]
    static void Main(string[] args){
        if(args.Length!=1)return;
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new ReaderWindow(args[0]));
    }
}
