using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Drawing;
using System.Windows.Forms;
using System.Collections.Generic;
using System.Web.Script.Serialization;
using System.Text.RegularExpressions;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;

class Center:Form {
 readonly WebView2 view=new WebView2();
 readonly Label state=new Label();
 readonly string root,report,record;
 readonly JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=32000000};
 readonly Button open=new Button();
 Dictionary<string,string> stored=new Dictionary<string,string>();
 bool locked,ready;
 FileStream guard;
 static string Pick(){
  using(var d=new OpenFileDialog{Title="매무새 · 작업 폴더에서 편집결과.html 또는 검수센터.html 선택",Filter="옷결 작업|편집결과.html;검수센터.html"})
   return d.ShowDialog()==DialogResult.OK?d.FileName:null;
 }
 static void Launch(string path){
  Process.Start(Application.ExecutablePath,"\""+path+"\"");
 }
 [STAThread] static void Main(string[] args){
  Application.EnableVisualStyles();
  Application.SetCompatibleTextRenderingDefault(false);
  try{
   string p=args.Length==0?Pick():Path.GetFullPath(args[0]);
   if(p==null)return;
   if(Directory.Exists(p))p=Path.Combine(p,File.Exists(Path.Combine(p,"편집결과.html"))?"편집결과.html":"검수센터.html");
   if(!File.Exists(p)||!Regex.IsMatch(Path.GetFileName(p),@"^(편집결과|검수센터|제품검수|원단대조|분류검토)\.html$"))throw new Exception("옷결 작업 폴더 또는 결과 파일을 선택하세요.");
   Application.Run(new Center(p));
  }catch(Exception ex){MessageBox.Show(ex.Message,"매무새");}
 }
 Center(string path){
  report=path;root=Path.GetDirectoryName(path);record=Path.Combine(root,"검수판정.json");
  Text="매무새   |   "+Path.GetFileName(root)+"   /   "+Path.GetFileNameWithoutExtension(path);
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  Width=1450;Height=930;MinimumSize=new Size(850,610);WindowState=FormWindowState.Maximized;
  Font=new Font("Malgun Gothic",9);
  var bar=new FlowLayoutPanel{Dock=DockStyle.Top,Height=42,BackColor=Color.FromArgb(48,49,51),Padding=new Padding(6,3,0,0)};
  open.Text="다른 작업 열기";open.Click+=delegate{string p=Pick();if(p!=null)Launch(p);};
  var folder=new Button{Text="결과 폴더 열기"};folder.Click+=delegate{Process.Start(root);};
  foreach(var btn in new[]{open,folder}){btn.Size=new Size(124,30);btn.ForeColor=Color.White;btn.FlatStyle=FlatStyle.Flat;btn.FlatAppearance.BorderSize=0;btn.BackColor=Color.FromArgb(76,77,79);bar.Controls.Add(btn);}
  state.AutoSize=true;state.ForeColor=Color.White;state.Margin=new Padding(15,9,0,0);state.Text="결과 불러오는 중…";bar.Controls.Add(state);
  view.Dock=DockStyle.Fill;Controls.Add(view);Controls.Add(bar);
  Shown+=Init;
  FormClosed+=delegate{if(guard!=null)guard.Dispose();};
 }
 void Follow(string link){
  try{
   var u=new Uri(link);
   if(!u.IsFile||u.IsUnc)return;
   string p=Path.GetFullPath(u.LocalPath);
   if(!p.StartsWith(root.TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase)||!File.Exists(p))return;
   if(Regex.IsMatch(p,@"\.(png|jpe?g|webp|psd|tiff?|bmp)$",RegexOptions.IgnoreCase))Process.Start(p);
   else if(p.EndsWith(".html")&&p!=report)Launch(p);
  }catch(Exception e){MessageBox.Show(e.Message);}
 }
 async void Init(object sender,EventArgs args){
  try{
   var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Otgyeol","ReviewCenter"));
   await view.EnsureCoreWebView2Async(env);
   var core=view.CoreWebView2;
   core.Settings.AreDevToolsEnabled=false;core.Settings.AreDefaultContextMenusEnabled=false;
   core.Settings.AreBrowserAcceleratorKeysEnabled=false;
   core.NewWindowRequested+=(s,e)=>{e.Handled=true;Follow(e.Uri);};
   core.NavigationStarting+=(s,e)=>{if(ready||e.Uri!=new Uri(report).AbsoluteUri){e.Cancel=true;Follow(e.Uri);}};
   core.WebMessageReceived+=Save;
   core.NavigationCompleted+=async(s,e)=>{
    if(ready||!e.IsSuccess)return;
    ready=true;
    state.Text="기존 검수 문서 · 파일로 기록 저장";
    if(Path.GetFileName(report)!="편집결과.html")return;
    try{
     await core.ExecuteScriptAsync("(()=>{const h=document.querySelector('header h1'),b=document.querySelector('header .brand');if(h&&b&&h.textContent==='옷결'&&b.textContent==='검수센터'){h.textContent='매무새';b.remove();document.title='매무새 · 편집 결과'}})()");
     await core.ExecuteScriptAsync("(()=>{const title=document.querySelector('header h1');if(title?.textContent.trim()!=='매무새')return;const logo=title.previousElementSibling;if(logo?.localName==='svg')logo.outerHTML='<svg width=\"35\" height=\"38\" aria-hidden=\"true\" xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 100 108\"><path fill=\"#59CBB5\" fill-rule=\"evenodd\" d=\"M 4 7 L 30 7 C 40 7 40 22 50 22 C 60 22 60 7 70 7 L 96 7 Q 98 7 97 9 L 89 25 Q 86 31 77 31 L 73 31 Q 70 31 70 34 L 70 88 Q 70 101 58 101 L 42 101 Q 30 101 30 88 L 30 34 Q 30 31 27 31 L 23 31 Q 14 31 11 25 L 3 9 Q 2 7 4 7 Z M 37 67 L 37 42 a 13.0 13.0 0 0 1 26.0 0 L 63 67 L 56 67 L 56 42 a 6.0 6.0 0 0 0 -12.0 0 L 44 67 Z\"/><circle cx=\"50\" cy=\"9\" r=\"4.5\" fill=\"#FF6421\"/></svg>';})()");
     if(await core.ExecuteScriptAsync("typeof rows==='undefined'||data.skip")=="true"){state.Text="이미지 미리보기 · 검수 생략";return;}
     guard=new FileStream(Path.Combine(root,".옷결검수.lock"),FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None,1,FileOptions.DeleteOnClose);
     if(File.Exists(record))stored=Read(File.ReadAllText(record));
     string script;
     using(var r=new StreamReader(typeof(Center).Assembly.GetManifestResourceStream("bridge.js")))script=r.ReadToEnd();
     locked=true;
     var result=await core.ExecuteScriptAsync("("+script+")("+json.Serialize(stored)+")");
     if(result=="null")throw new Exception("검수 화면 버전을 확인하세요.");
     state.Text="자동 저장 켜짐   ·   판정 "+result+"건 복원";
    }catch(Exception err){locked=false;state.Text="자동 저장 꺼짐 · 검토 기록 저장 버튼을 사용하세요";MessageBox.Show("다른 검수 창이나 폴더 권한, 판정 파일을 확인하세요.\n"+err.Message,"자동 저장 불가");}
   };
   core.Navigate(new Uri(report).AbsoluteUri);
  }catch(Exception ex){MessageBox.Show("매무새를 시작하지 못했습니다. WebView2 설치 상태를 확인하세요.\n"+ex.Message);Close();}
 }
 Dictionary<string,string> Read(string raw){
  var map=json.Deserialize<Dictionary<string,string>>(raw);
  if(map==null)throw new Exception("판정 형식 오류");
  foreach(var pair in map)if(!Regex.IsMatch(pair.Key,"^[a-f0-9]{64}$")||!Regex.IsMatch(pair.Value,"^(대기|승인|반려|보류)$"))throw new Exception("판정 값 오류");
  return map;
 }
 void Save(object sender,CoreWebView2WebMessageReceivedEventArgs e){
  if(!locked||e.Source!=new Uri(report).AbsoluteUri)return;
  string tmp=record+"."+Guid.NewGuid().ToString("N")+".tmp";
  try{
   var packet=json.Deserialize<Dictionary<string,object>>(e.WebMessageAsJson);
   var delta=Read(json.Serialize(packet["delta"]));
   var context=(Dictionary<string,object>)packet["context"];
   var origin=(string)packet["origin"];
   if(origin!="direct" && origin!="import")throw new Exception("기록 출처 오류");
   var history=new StringBuilder();
   foreach(var pair in delta){
    string prev;
    if(!stored.TryGetValue(pair.Key,out prev))prev="대기";
    if(pair.Value==prev)continue;
    history.AppendLine(json.Serialize(new {version=1,at=DateTimeOffset.Now.ToString("o"),origin=origin,key=pair.Key,previous=prev,decision=pair.Value,photo=context[pair.Key]}));
   }
   var next=new Dictionary<string,string>(stored);
   foreach(var pair in delta)next[pair.Key]=pair.Value;
   File.WriteAllText(tmp,json.Serialize(next),new UTF8Encoding(false));
   if(File.Exists(record))File.Replace(tmp,record,null);else File.Move(tmp,record);
   stored=next;
   state.Text="자동 저장 완료   ·   "+DateTime.Now.ToString("HH:mm:ss")+"   ·   검수판정.json";
   if(history.Length>0){
    try{File.AppendAllText(Path.Combine(root,"검수피드백.jsonl"),history.ToString(),new UTF8Encoding(false));}
    catch(Exception err){state.Text="판정 저장 완료 · 피드백 기록 실패";MessageBox.Show("판정은 저장됐지만 변경 이력을 저장하지 못했습니다.\\n"+err.Message);}
   }
   view.CoreWebView2.PostWebMessageAsString("saved");
  }catch(Exception ex){state.Text="저장 실패 · 검토 기록 저장 버튼을 사용하세요";MessageBox.Show(ex.Message,"판정 저장 실패");}
 }
}
