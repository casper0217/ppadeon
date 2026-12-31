using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;

class Compare:Form {
 readonly WebView2 view=new WebView2();
 readonly RichTextBox log=new RichTextBox {ReadOnly=true, Dock=DockStyle.Fill, BackColor=Color.FromArgb(31,32,34), ForeColor=Color.White, BorderStyle=BorderStyle.None};
 readonly FlowLayoutPanel bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=50,Padding=new Padding(7)};
 string page,work;
 readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=16000000};
 string activeId;
 void Record(object sender,CoreWebView2WebMessageReceivedEventArgs e){
  if(page==null || e.Source!=new Uri(page).AbsoluteUri)return;
  var core=view.CoreWebView2;
  try{
   var dir=Path.GetDirectoryName(page);
   var target=Path.Combine(dir,"비교판정.json");
   var msg=e.TryGetWebMessageAsString();
   if(msg=="read"){
    activeId=null;
    var config=json.Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(dir,"experiment.json")));
    var id=(string)config["id"];
    var prior=File.Exists(target)?File.ReadAllText(target):"";
    if(prior!="" && (string)json.Deserialize<Dictionary<string,object>>(prior)["id"]!=id)throw new InvalidDataException();
    activeId=id;
    core.PostWebMessageAsString("load:"+prior);
    return;
   }
   var obj=json.Deserialize<Dictionary<string,object>>(msg);
   if(activeId==null || (string)obj["id"]!=activeId || !obj.ContainsKey("answers") || !obj.ContainsKey("results"))throw new InvalidDataException();
   var tmp=target+Guid.NewGuid().ToString("N")+".tmp";
   File.WriteAllText(tmp,msg,new UTF8Encoding(false));
   if(File.Exists(target))File.Replace(tmp,target,null);
   else File.Move(tmp,target);
   core.PostWebMessageAsString("saved");
  }catch(Exception){core.PostWebMessageAsString("error");}
 }
 bool running;
 static string Quote(string path){return "\""+(path.EndsWith("\\")?path+"\\":path)+"\"";}
 [STAThread] static void Main(string[] args){
  Application.EnableVisualStyles();
  Application.Run(new Compare(args));
 }
 Button Add(string text,Action action){
  Button b=new Button{Text=text,Size=new Size(158,32),FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(66,68,71)};
  b.Click+=delegate{try{action();}catch(Exception e){MessageBox.Show(e.Message);}};
  bar.Controls.Add(b);return b;
 }
 internal Compare(string[] args){
  Text="옷결   /   매무새 비교 검수";
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  Font=new Font("Malgun Gothic",10);ForeColor=Color.White;BackColor=Color.FromArgb(47,49,52);
  Width=1400;Height=900;MinimumSize=new Size(900,600);WindowState=FormWindowState.Maximized;
  Add("새 비교 시작",Run).BackColor=Color.FromArgb(144,78,43);
  Add("비교 결과 열기",delegate{
   using(var d=new OpenFileDialog{Filter="비교 검수|매무새_비교.html"})
    if(d.ShowDialog()==DialogResult.OK)ShowPage(d.FileName);
  });
  Add("결과 폴더",delegate{if(work!=null)Process.Start(work);});
  view.Dock=DockStyle.Fill;view.Visible=false;
  log.Text="\n  최대 활용형  /  최소 활용형\n\n  새 비교 시작을 누르고 촬영 사진이 들어 있는 폴더와 저장할 폴더를 선택하세요.\n  상품표는 선택 사항입니다. 선택한 폴더 바로 아래의 사진으로 두 번 편집합니다.\n  각 방식의 PNG와 원본 복사본이 저장됩니다. 처음에는 3~5장을 권장합니다.\n\n  판정 결과는 기존 매무새와 별도로 저장합니다.";
  Controls.Add(log);Controls.Add(view);Controls.Add(bar);
  FormClosing+=delegate(object s,FormClosingEventArgs e){if(running){e.Cancel=true;MessageBox.Show("비교 작업이 진행 중입니다. 완료 후 닫아 주세요.");}};
  Shown+=delegate{if(args.Length==1)ShowPage(Path.GetFullPath(args[0]));};
 }
 async void ShowPage(string p){
  try{
   if(!File.Exists(p)||Path.GetFileName(p)!="매무새_비교.html")throw new Exception("매무새_비교.html을 선택하세요.");
   page=p;work=Path.GetDirectoryName(p);activeId=null;
   if(view.CoreWebView2==null){
    var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Otgyeol","Compare"));
    await view.EnsureCoreWebView2Async(env);
    view.CoreWebView2.NavigationStarting+=(s,e)=>{if(e.Uri!=new Uri(page).AbsoluteUri&&!e.Uri.StartsWith("blob:"))e.Cancel=true;};
    view.CoreWebView2.NewWindowRequested+=(s,e)=>{e.Handled=true;};
    view.CoreWebView2.WebMessageReceived+=Record;
   }
   view.Visible=true;log.Visible=false;
   if(view.Source==new Uri(p))view.Reload();else view.Source=new Uri(p);
  }catch(Exception e){MessageBox.Show(e.Message);}
 }
 void Run(){
  string source,dest,sku="";
  using(var d=new FolderBrowserDialog{Description="촬영 원본 폴더"}){
   if(d.ShowDialog()!=DialogResult.OK)return;
   source=d.SelectedPath;
   d.Description="비교 결과 저장 위치";d.SelectedPath=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
   if(d.ShowDialog()!=DialogResult.OK)return;
   dest=d.SelectedPath;
  }
  using(var d=new OpenFileDialog{Title="상품표 선택 · 없으면 취소",Filter="상품표|*.xlsx"}){
   if(d.ShowDialog()==DialogResult.OK)sku=" "+Quote(d.FileName);
  }
  var psi=new ProcessStartInfo(Path.Combine(Application.StartupPath,@"runtime\python.exe"),"-B -X utf8 "+Quote(Path.Combine(Application.StartupPath,@"app\compare_ai.py"))+" "+Quote(source)+" "+Quote(dest)+sku){
   UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
  };
  var proc=new Process{StartInfo=psi};
  view.Visible=false;log.Visible=true;log.Clear();work=null;
  DataReceivedEventHandler line=delegate(object s,DataReceivedEventArgs e){
   if(e.Data==null)return;
   BeginInvoke(new Action(delegate{
    if(work==null&&Directory.Exists(e.Data))work=e.Data;
    log.AppendText(e.Data+"\n");log.ScrollToCaret();
   }));
  };
  proc.OutputDataReceived+=line;proc.ErrorDataReceived+=line;
  proc.Start();running=true;bar.Enabled=false;proc.BeginOutputReadLine();proc.BeginErrorReadLine();
  System.Threading.Tasks.Task.Run(delegate{
   proc.WaitForExit();
   BeginInvoke(new Action(delegate{
    running=false;bar.Enabled=true;
    if(proc.ExitCode==0&&work!=null)ShowPage(Path.Combine(work,"매무새_비교.html"));
    else log.AppendText("비교 작업이 완료되지 않았습니다. 위 기록을 확인하세요.\n");
    proc.Dispose();
   }));
  });
 }
}
