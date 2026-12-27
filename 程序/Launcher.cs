using System;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Diagnostics;
using Windows.Media.Ocr;
using Windows.Globalization;
using Windows.Storage.Streams;
using Windows.Graphics.Imaging;
[assembly:System.Reflection.AssemblyVersion("2.5.0.0")]
[assembly:System.Reflection.AssemblyFileVersion("2.5.0.0")]
[assembly:System.Reflection.AssemblyProduct("拾文")]

class Shiwen {
    static T Read<T>(Windows.Foundation.IAsyncOperation<T> operation) {
        while(operation.Status==Windows.Foundation.AsyncStatus.Started) System.Threading.Thread.Sleep(10);
        return operation.GetResults();
    }
    static int Recognize() {
        var engine=OcrEngine.TryCreateFromLanguage(new Language("zh-Hans-CN"));
        if(engine==null) return 3;
        using(var input=Console.OpenStandardInput())
        using(var stream=new InMemoryRandomAccessStream()) {
            var bytes=new MemoryStream();
            input.CopyTo(bytes);
            var writer=new DataWriter(stream);
            writer.WriteBytes(bytes.ToArray());
            Read<uint>(writer.StoreAsync());
            writer.DetachStream(); writer.Dispose(); stream.Seek(0);
            var decoder=Read(BitmapDecoder.CreateAsync(stream));
            if((long)decoder.PixelWidth*decoder.PixelHeight>16000000) return 4;
            using(var bitmap=Read(decoder.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8,BitmapAlphaMode.Premultiplied))) {
                var result=Read(engine.RecognizeAsync(bitmap));
                using(var output=new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false))) {
                    foreach(var line in result.Lines) output.WriteLine(line.Text);
                }
            }
        }
        return 0;
    }

    [STAThread]
    public static int Main(string[] args) {
        if(args.Length==1 && args[0]=="--ocr") {
            try { return Recognize(); } catch { return 2; }
        }
        try {
            string root=AppDomain.CurrentDomain.BaseDirectory;
            string script=Path.Combine(root, "程序", "server.py");
            if(!File.Exists(script)) throw new Exception("请将“拾文.exe”和“程序”文件夹放在一起，解压后再打开。");
            string python=Path.Combine(root,"runtime","pythonw.exe");
            if(!File.Exists(python)) python=@"D:\anaconda3\pythonw.exe";
            if(!File.Exists(python)) python="pythonw.exe";
            bool headless=args.Length==1 && args[0]=="--no-open";
            var start=new ProcessStartInfo(python, "-B \""+script+"\""+(headless?" --no-open":""));
            start.WorkingDirectory=root;
            start.UseShellExecute=false;
            start.CreateNoWindow=true;
            if(Path.IsPathRooted(python)) {
                string home=Path.GetDirectoryName(python);
                start.EnvironmentVariables["PATH"]=home+";"+Path.Combine(home,@"Library\bin")+";"+Environment.GetEnvironmentVariable("PATH");
            }
            start.EnvironmentVariables["PYTHONUTF8"]="1";
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            using(var child=Process.Start(start)) {
                if(child.WaitForExit(4000) && child.ExitCode!=0) throw new Exception("请查看同目录的启动日志，或双击“程序”中的“诊断启动.cmd”检查 Python 依赖。");
            }
            return 0;
        } catch(Exception ex) {
            MessageBox.Show(ex.Message,"拾文 · 公众号历史文章 · 无法启动",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
