using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Diagnostics;
using System.Text;
using System.Web.Script.Serialization;
using System.Threading.Tasks;

public sealed class Training68 : Form
{
    readonly string home;
    readonly Label drop = new Label();
    readonly TextBox history = new TextBox();
    readonly FlowLayoutPanel bar = new FlowLayoutPanel();
    bool busy;

    public Training68(string root)
    {
        home=root;
        Text="옷결 9.3.0  |  학습센터";
        BackColor=Color.White;
        Font=new Font("Malgun Gothic",11);
        ForeColor=Color.FromArgb(23,56,59);
        StartPosition=FormStartPosition.CenterParent;
        ClientSize=new Size(730,540);
        MinimumSize=new Size(600,450);
        Padding=new Padding(24);
        drop.Dock=DockStyle.Top;
        drop.Height=145;
        drop.BackColor=Color.FromArgb(229,244,240);
        drop.TextAlign=ContentAlignment.MiddleCenter;
        drop.Font=new Font(Font.FontFamily,13,FontStyle.Bold);
        drop.Text="촬영 원본과 편집본을 여기에 놓으세요\n\n한 세트 2~4장    ·    JPG, PNG, PSD";
        drop.Cursor=Cursors.Hand;
        drop.Click+=delegate{Choose();};
        AllowDrop=true;
        DragEnter+=(o,e)=>e.Effect=!busy&&e.Data.GetDataPresent(DataFormats.FileDrop)?DragDropEffects.Copy:DragDropEffects.None;
        DragDrop+=(o,e)=>ProcessSet((string[])e.Data.GetData(DataFormats.FileDrop));
        bar.Dock=DockStyle.Top;
        bar.Height=72;
        bar.Padding=new Padding(0,10,0,10);
        Add("파일 선택",delegate{Choose();});
        Add("폴더 등록",delegate{
            using(var f=new FolderBrowserDialog()){
                if(f.ShowDialog(this)==DialogResult.OK)ProcessSet(new[]{f.SelectedPath});
            }
        });
        Add("고급 설정",delegate{
            using(var panel=new Review(home))panel.ShowDialog(this);
            ProcessSet(null);
        });
        history.Dock=DockStyle.Fill;
        history.Multiline=true;
        history.ReadOnly=true;
        history.BorderStyle=BorderStyle.None;
        history.ScrollBars=ScrollBars.Vertical;
        history.BackColor=Color.White;
        Controls.Add(history);
        Controls.Add(bar);
        Controls.Add(drop);
        Shown+=delegate{ProcessSet(null);};
        FormClosing+=(o,e)=>{if(busy)e.Cancel=true;};
    }
    void Add(string label,EventHandler handler)
    {
        var button=new Button{Text=label,Width=150,Height=42,FlatStyle=FlatStyle.Flat,
            ForeColor=Color.White,BackColor=Color.FromArgb(14,99,82)};
        button.Click+=handler;
        bar.Controls.Add(button);
    }
    void Choose()
    {
        using(var dialog=new OpenFileDialog{Multiselect=true,Filter="원본 및 편집본|*.jpg;*.jpeg;*.png;*.psd"}){
            if(dialog.ShowDialog(this)==DialogResult.OK)ProcessSet(dialog.FileNames);
        }
    }
    async void ProcessSet(string[] paths)
    {
        if(busy)return;
        busy=true;
        drop.Enabled=bar.Enabled=false;
        history.Text=paths==null?"목록 불러오는 중":"사진을 연결하고 보정 차이를 분석하는 중입니다.";
        string request=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString("N")+".json");
        try{
            File.WriteAllText(request,new JavaScriptSerializer().Serialize(new{paths=paths}),new UTF8Encoding(false));
            string args="-Bu -X utf8 app/track65.py "+(paths==null?"overview":"sets")+" \""+request+"\"";
            var info=new ProcessStartInfo(Path.Combine(home,"runtime","python.exe"),args){
                WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            using(var proc=Process.Start(info)){
                var output=proc.StandardOutput.ReadToEndAsync();
                var error=proc.StandardError.ReadToEndAsync();
                await Task.Run((Action)proc.WaitForExit);
                history.Text=((await output)+(await error)).Replace("\r\n","\n").Replace("\n",Environment.NewLine);
            }
        }catch(Exception e){history.Text="등록 확인 필요 · "+e.Message;}
        finally{
            busy=false;
            drop.Enabled=bar.Enabled=true;
            try{File.Delete(request);}catch(IOException){}
        }
    }
}
