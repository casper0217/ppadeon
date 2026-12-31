using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
[assembly:System.Reflection.AssemblyVersion("9.3.0.0")]
[assembly:System.Reflection.AssemblyFileVersion("9.3.0.0")]
class Tether:Form {
 static void OpenCenter(string path){
  string app=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"매무새.exe");
  try{
   Process.Start(new ProcessStartInfo(app,"\""+Path.GetFullPath(path)+"\""){UseShellExecute=false,WorkingDirectory=AppDomain.CurrentDomain.BaseDirectory});
  }catch(Exception ex){
   if(MessageBox.Show("매무새를 시작할 수 없습니다.\n"+ex.Message+"\n브라우저로 열까요?","옷결",MessageBoxButtons.YesNo)==DialogResult.Yes)Process.Start(path);
  }
 }
 CheckBox skipReview;
 string jobFolder="",attentionFolder="";
 Button attention,training;

 [System.Runtime.InteropServices.DllImport("uxtheme.dll",CharSet=System.Runtime.InteropServices.CharSet.Unicode)]
 static extern int SetWindowTheme(IntPtr h,string name,string id);
 [System.Runtime.InteropServices.DllImport("dwmapi.dll")]
 static extern int DwmSetWindowAttribute(IntPtr h,int attr,ref int val,int size);
 protected override void OnHandleCreated(EventArgs e){
  base.OnHandleCreated(e);
  if(!SystemInformation.HighContrast){
   int on=1;
   if(DwmSetWindowAttribute(Handle,20,ref on,4)!=0)DwmSetWindowAttribute(Handle,19,ref on,4);
  }
 }
 sealed class Selector:ComboBox {
  public Selector(){SetStyle(ControlStyles.UserPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.ResizeRedraw,true);}
  protected override void OnSelectedIndexChanged(EventArgs e){base.OnSelectedIndexChanged(e);Invalidate();}
  protected override void OnGotFocus(EventArgs e){base.OnGotFocus(e);Invalidate();}
  protected override void OnLostFocus(EventArgs e){base.OnLostFocus(e);Invalidate();}
  protected override void OnPaint(PaintEventArgs e){
   Graphics g=e.Graphics;
   g.Clear(Enabled?Field:ConsoleBg);
   using(var p=new Pen(Focused?Fire:Color.FromArgb(98,97,93)))g.DrawRectangle(p,0,0,Width-1,Height-1);
   TextRenderer.DrawText(g,Text,Font,new Rectangle(5,0,Width-28,Height),Enabled?Paper:Muted,TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis);
   int x=Width-13,y=Height/2;
   g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
   using(var p=new Pen(Muted,1.6f))g.DrawLines(p,new Point[]{new Point(x-4,y-2),new Point(x,y+2),new Point(x+4,y-2)});
  }
 }
 ComboBox level=new Selector(); ComboBox speed=new Selector(); ComboBox mode=new Selector();
 Process job;
 TextBox input,output,log;
 CheckBox fabric,mirror,pins,shape,include,detail,jpgOut,allCuts,pngOut,psdOut;
 Button run,finish,stop,first,second;
 Label progress,status,sourceLabel,targetLabel;
 static readonly Color Ink=Color.FromArgb(20,20,19), Paper=Color.FromArgb(221,216,202), Fire=Color.FromArgb(234,115,60), Surface=Color.FromArgb(41,41,40), Field=Color.FromArgb(56,56,55), Rule=Color.FromArgb(75,74,70), Muted=Color.FromArgb(188,183,171), ConsoleBg=Color.FromArgb(29,29,28);
 sealed class Tick : CheckBox {
  public Tick(){DoubleBuffered=true;Cursor=Cursors.Hand;UseVisualStyleBackColor=false;}
  protected override void OnPaint(PaintEventArgs e){
   var g=e.Graphics;g.Clear(BackColor);
   int y=(Height-16)/2;
   Color c=Enabled?ForeColor:Color.FromArgb(135,130,119);
   if(Checked){
    using(var b=new SolidBrush(Enabled?Fire:Color.FromArgb(183,175,157)))g.FillRectangle(b,1,y,16,16);
    g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
    using(var pen=new Pen(Ink,2))g.DrawLines(pen,new Point[]{new Point(4,y+8),new Point(8,y+12),new Point(14,y+4)});
   }else using(var pen=new Pen(c))g.DrawRectangle(pen,1,y,15,15);
   TextRenderer.DrawText(g,Text,Font,new Rectangle(21,0,Width-21,Height),c,TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine);
   if(Focused&&ShowFocusCues)ControlPaint.DrawFocusRectangle(g,ClientRectangle,c,BackColor);
  }
 }
 protected override void OnPaint(PaintEventArgs e){
  base.OnPaint(e);var g=e.Graphics;
  using(var b=new SolidBrush(Ink)){g.FillRectangle(b,0,0,760,60);g.FillRectangle(b,0,426,760,178);}
  using(var b=new SolidBrush(ConsoleBg))g.FillRectangle(b,20,465,720,100);
  using(var pen=new Pen(Rule)){g.DrawLine(pen,26,98,732,98);g.DrawLine(pen,26,665,732,665);}
  g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;

 }
 Label modeHint;
 string catalogPath="";
 Button catalogButton;
 CheckBox linkProducts,warnTags;
 Label catalogName;
 readonly ToolTip skuTip=new ToolTip();
 void skuRow(){
  linkProducts=(CheckBox)add(new Tick(),"상품 정보 연동",26,198,137,32);
  catalogName=(Label)add(new Label(),"엑셀(.xlsx)을 등록하세요",168,204,302,25);
  catalogName.ForeColor=Muted;catalogName.AutoEllipsis=true;
  warnTags=(CheckBox)add(new Tick(),"바코드 누락 감지",474,198,159,32);
  warnTags.Checked=true;
  catalogButton=button("엑셀 등록",634,195,98,delegate{PickCatalog();});
  skuTip.SetToolTip(warnTags,"상품이 바뀌었는데 코드가 없으면 별도 폴더로 분류합니다.");
  skuTip.SetToolTip(linkProducts,"엑셀을 등록한 뒤 상품마다 택을 먼저 촬영하세요. 체크를 해제하면 일반 분류로 돌아갑니다.");
  linkProducts.CheckedChanged+=(o,e)=>{
   if(linkProducts.Checked&&catalogPath.Length==0){linkProducts.Checked=false;PickCatalog();return;}
   warnTags.Enabled=linkProducts.Checked&&linkProducts.Enabled;
  };
 }
 void PickCatalog(){
  using(var f=new OpenFileDialog{Filter="엑셀 상품표|*.xlsx",Title="상품 정보 등록 · 상품명과 품번 또는 바코드가 있는 엑셀 선택"}){
   if(f.ShowDialog(this)!=DialogResult.OK)return;
   LoadCatalog(f.FileName);
  }
 }
 async void LoadCatalog(string file){
  string root=AppDomain.CurrentDomain.BaseDirectory;
  var pi=new ProcessStartInfo(Path.Combine(root,@"runtime\python.exe"),"-B -X utf8 app/sku_catalog.py \""+file+"\""){
   WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,
   StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
  string result="";
  monitor.Stop();checking=true;
  run.Enabled=training.Enabled=review.Enabled=mode.Enabled=catalogButton.Enabled=linkProducts.Enabled=warnTags.Enabled=false;
  status.Text="상품 정보 확인 중…";
  try{
   using(var task=Process.Start(pi)){
    var stdout=task.StandardOutput.ReadToEndAsync();var stderr=task.StandardError.ReadToEndAsync();
    await System.Threading.Tasks.Task.Run((Action)task.WaitForExit);
    result=(await stdout).Trim();string err=(await stderr).Trim();
    if(task.ExitCode!=0||result.Length==0)throw new Exception(result.Length>0?result:err);
   }
   if(IsDisposed)return;
   catalogPath=file;
   catalogName.Text=Path.GetFileName(file);
   skuTip.SetToolTip(catalogName,file+"\n"+result);
   catalogButton.Text="엑셀 변경";
   linkProducts.Checked=true;
   status.Text=result;
   log.AppendText("상품표 등록 · "+catalogName.Text+" · "+result+Environment.NewLine);
  }catch(Exception ex){
   linkProducts.Checked=false;
   status.Text="등록 실패 · 상품 정보 연동 꺼짐";
   MessageBox.Show(this,ex.Message,"상품표 확인");
  }finally{
   checking=false;
   if(!IsDisposed){enable(true);monitor.Start();}
  }
 }
 void theme(){
  Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
  modeHint=(Label)add(new Label(),"",26,69,706,25);modeHint.ForeColor=Muted;
  DoubleBuffered=true;BackColor=Surface;ForeColor=Paper;
  var bold=new Font(Font,FontStyle.Bold);
  foreach(Control c in Controls){
   if(c is Tick){c.BackColor=c.Top<60?Ink:Surface;c.ForeColor=Paper;}
   if(c is ComboBox){var combo=(ComboBox)c;combo.FlatStyle=FlatStyle.Flat;combo.BackColor=Field;combo.ForeColor=Paper;
    combo.DrawMode=DrawMode.OwnerDrawFixed;
    combo.ItemHeight=22;
    combo.DrawItem+=(o,e)=>{
     bool focus=(e.State & DrawItemState.Selected)!=0;
     using(var brush=new SolidBrush(focus?Rule:Field))e.Graphics.FillRectangle(brush,e.Bounds);
     var bounds=e.Bounds;bounds.X+=4;bounds.Width-=4;
     TextRenderer.DrawText(e.Graphics,e.Index<0?combo.Text:combo.GetItemText(combo.Items[e.Index]),combo.Font,bounds,combo.Enabled?Paper:Muted,TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine);
     e.DrawFocusRectangle();
    };
   }
   if(c is Button){
    var b=(Button)c;b.Cursor=Cursors.Hand;b.Font=bold;
    bool primary=b==run;
    Color fill=primary?Fire:b==review?Ink:Rule;
    b.ForeColor=primary?Ink:Paper;
    b.BackColor=b.Enabled?fill:ConsoleBg;
    b.FlatAppearance.MouseOverBackColor=primary?Color.FromArgb(241,140,90):Color.FromArgb(99,87,77);
    b.FlatAppearance.MouseDownBackColor=primary?Color.FromArgb(227,121,75):Color.FromArgb(120,65,37);
    b.EnabledChanged+=(o,e)=>{b.BackColor=b.Enabled?fill:ConsoleBg;};
    b.Paint+=(o,e)=>{
     if(b.Enabled)return;
     e.Graphics.Clear(ConsoleBg);
     TextRenderer.DrawText(e.Graphics,b.Text,b.Font,b.ClientRectangle,Color.FromArgb(162,159,149),TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine);
    };
   }
  }
  foreach(var field in new[]{input,output}){field.BorderStyle=BorderStyle.FixedSingle;field.BackColor=Field;field.ForeColor=Paper;}
  sourceLabel.Font=targetLabel.Font=bold;
  keyHint.ForeColor=learnStatus.ForeColor=Muted;
  status.SetBounds(26,393,706,26);status.BackColor=Ink;status.ForeColor=Fire;status.Font=bold;
  log.SetBounds(28,430,704,86);log.BorderStyle=BorderStyle.None;log.BackColor=ConsoleBg;log.ForeColor=Paper;
  progress.BackColor=Ink;progress.ForeColor=Paper;progress.AutoEllipsis=true;progress.SetBounds(26,530,708,27);
  apiReview.Top=310;keyButton.Top=309;keyHint.Top=316;
  fabric.Top=344;mirror.Top=344;
  attention.Top=575;review.Top=575;training.Top=575;
  learnStatus.Top=637;settings84.Top=631;
  foreach(Control c in Controls){
   if(c.Top>=195&&c!=catalogButton&&c!=catalogName&&c!=linkProducts&&c!=warnTags)c.Top+=42;
  }
  ClientSize=new Size(760,734);
 }
 Control add(Control a,string text,int x,int y,int w,int h){
  a.Text=text;a.SetBounds(x,y,w,h);Controls.Add(a);return a;
 }
 Button button(string title,int x,int y,int w,EventHandler action){
  Button b=(Button)add(new Button(),title,x,y,w,38);
  b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.BackColor=Ink;b.ForeColor=Color.White;
  b.Click+=action;return b;
 }
 void browse(TextBox t){
  using(var f=new FolderBrowserDialog()){
   f.Description="폴더를 선택하세요";f.SelectedPath=t.Text;
   if(f.ShowDialog()==DialogResult.OK)t.Text=f.SelectedPath;
  }
 }
 void enable(bool idle){
  if(settings84!=null)settings84.Enabled=idle; if(review!=null)review.Enabled=idle&&!checking;
  if(training!=null)training.Enabled=idle&&!checking;
  if(skipReview!=null){skipReview.Enabled=idle&&mode.SelectedIndex!=3;skipReview.Visible=mode.SelectedIndex==1;}
  input.Enabled=output.Enabled=first.Enabled=second.Enabled=include.Enabled=run.Enabled=idle;
  level.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;level.Enabled=idle&&shape.Checked;pins.Enabled=idle;pins.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;shape.Enabled=idle;shape.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2; speed.Enabled=idle; speed.Visible=mode.SelectedIndex==2; mode.Enabled=idle;
  bool resume=mode.SelectedIndex==3;
  modeHint.Visible=resume||mode.SelectedIndex==0;
  modeHint.Text=resume?"기존 작업 폴더에서 중단되거나 실패한 사진의 편집을 이어갑니다.":"촬영 폴더의 사진을 상품별로 분류합니다. 누끼와 편집은 진행하지 않습니다.";
  sourceLabel.Text=resume?"작업 폴더":"촬영 폴더";
  catalogButton.Visible=linkProducts.Visible=catalogName.Visible=warnTags.Visible=!resume;
  catalogButton.Enabled=linkProducts.Enabled=idle&&!resume;
  warnTags.Enabled=idle&&!resume&&linkProducts.Checked;
  output.Enabled=second.Enabled=idle&&!resume;
  targetLabel.Text=resume?"기존 위치":"결과 폴더";
  output.Visible=second.Visible=targetLabel.Visible=!resume;
  if(idle && resume && job==null)status.Text="qa_manifest.json이 있는 옷결_날짜_시간 폴더를 선택하세요.";
  detail.Enabled=jpgOut.Enabled=pngOut.Enabled=psdOut.Enabled=idle;
  pngOut.Visible=psdOut.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
  jpgOut.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
  detail.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
  allCuts.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;allCuts.Enabled=idle;
  include.Visible=mode.SelectedIndex==2;
  if(skipReview!=null){
   skipReview.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
   skipReview.SetBounds(443,63,110,32);
   if(mode.SelectedIndex==2){speed.SetBounds(562,65,170,32);}
   else allCuts.SetBounds(405,242,165,32);
  }
  ReviewControls(idle);
  finish.Enabled=!idle && mode.SelectedIndex==2;
  stop.Enabled=!idle;
  if(idle)paused=false;
  stop.Text=mode.SelectedIndex==2?"촬영 종료 및 저장":mode.SelectedIndex==0?"분류 중단":"현재 장 후 중단 ▾";
  run.Text=mode.SelectedIndex==0?"분류 시작":mode.SelectedIndex==1?"일괄 편집 시작":resume?"이어하기":"감시 시작";
 }
 readonly Stopwatch elapsed=new Stopwatch();
 Timer clock=new Timer();
 string caption;
 int totalPhotos,edited;
 double editStart;
 string duration(double sec){
  var t=TimeSpan.FromSeconds(Math.Max(0,sec));
  return ((int)t.TotalHours).ToString("00")+":"+t.Minutes.ToString("00")+":"+t.Seconds.ToString("00");
 }
 void displayTime(){
  double s=elapsed.Elapsed.TotalSeconds;
  string eta=edited>0 && totalPhotos>edited?"편집 약 "+duration((s-editStart)*(totalPhotos-edited)/edited)+" 남음":edited>0 && edited>=totalPhotos?"마무리 중":"시간 계산 중";
  Text=caption+"   |   "+(elapsed.IsRunning?"경과 "+duration(s)+"   ·   "+eta:"총 소요 "+duration(s));
 }
 void write(string line){
  if(line==null||IsDisposed)return;
  BeginInvoke((Action)delegate{
   if(elapsed.IsRunning){
    var m=System.Text.RegularExpressions.Regex.Match(line,@"분류 완료 · 누끼 대상 ([0-9]+)장$");
    if(m.Success)totalPhotos+=int.Parse(m.Groups[1].Value);
    m=System.Text.RegularExpressions.Regex.Match(line,@"^파일 저장 ([0-9]+) · 대기 [0-9]+ · 실패/부분 ([0-9]+)");
    if(m.Success){
     if(editStart==0)editStart=elapsed.Elapsed.TotalSeconds;
     edited=int.Parse(m.Groups[1].Value)+int.Parse(m.Groups[2].Value);
    }
   }
   if(line=="검수 제외")skipBatch=true;
   if(line.StartsWith("일시정지 완료")){
    paused=true; stop.Text="계속 / 종료 선택"; stop.Enabled=!run.Enabled;
    if(elapsed.IsRunning){elapsed.Stop();clock.Stop();displayTime();}
   }
   if(line=="편집 재개"){
    paused=false;stop.Text="현재 장 후 중단 ▾";stop.Enabled=!run.Enabled;
    if(mode.SelectedIndex==1&&!run.Enabled){elapsed.Start();clock.Start();}
   }
   if(line.StartsWith("편집 마감 · "))stop.Enabled=false;
   if(line=="편집결과.html 준비 완료" && jobFolder.Length>0){
    string resultPath=Path.Combine(jobFolder,"편집결과.html");
    try{if(File.Exists(resultPath))OpenCenter(resultPath);}
    catch(Exception){log.AppendText("결과 폴더의 편집결과.html을 직접 열어 주세요."+Environment.NewLine);}
   }
   if(line.StartsWith("작업 위치 · ")){jobFolder=line.Substring("작업 위치 · ".Length);attentionFolder="";attention.Enabled=false;return;}
   if(line.StartsWith("검토 위치 · ")){attentionFolder=line.Substring("검토 위치 · ".Length);attention.Enabled=Directory.Exists(attentionFolder);return;}
   if(line.StartsWith("작업 요약 · "))progress.Text=line.Substring("작업 요약 · ".Length);
   if(line.StartsWith("상품 확인 · "))progress.Text=line;
   if(log.TextLength>64000)log.Text=log.Text.Substring(32000);log.AppendText(line+Environment.NewLine);if(line.StartsWith("파일 저장 ") && line.Contains(" · 대기 "))progress.Text=line;else status.Text=line;});
 }
 bool paused,skipBatch;
 void stopChoice(){
  if(mode.SelectedIndex==0||mode.SelectedIndex==2){
   send("stop");finish.Enabled=stop.Enabled=false;status.Text="저장 중 · 잠시 기다려 주세요.";return;
  }
  var menu=new ContextMenuStrip();
  menu.Font=Font;
  menu.Items.Add(paused?"계속 편집":"일시정지",null,delegate{
   if(!stop.Enabled)return;
   stop.Enabled=false;
   send(paused?"continue":"pause");
   status.Text=paused?"재개 요청 중":"분류 또는 현재 사진 마무리 후 정지합니다.";
  });
  menu.Items.Add("저장 후 중단 · 종합 검수 생략",null,delegate{endBatch("stop-save");});
  var reviewEnd=menu.Items.Add("검수 후 종료 · 저장 완료분만",null,delegate{endBatch("stop-review");});
  reviewEnd.Enabled=!skipBatch;
  menu.Closed+=(o,e)=>BeginInvoke((Action)delegate{menu.Dispose();});
  menu.Show(stop,0,stop.Height);
 }
 void endBatch(string command){
  if(!stop.Enabled)return;
  stop.Enabled=false;finish.Enabled=false;
  send(command);status.Text="작업을 마무리합니다.";
 }
 void send(string s){
  try{job.StandardInput.WriteLine(s);job.StandardInput.Flush();}
  catch(Exception e){write(e.Message);}
 }
 void start(object sender,EventArgs args){
  if(checking)return;
  string root=Path.GetDirectoryName(typeof(Tether).Assembly.Location);
  string py=Path.Combine(root,@"runtime\python.exe");
  if(!File.Exists(py))py=Path.Combine(root,@".venv\Scripts\python.exe");
  bool resume=mode.SelectedIndex==3;
  modeHint.Visible=resume||mode.SelectedIndex==0;
  modeHint.Text=resume?"기존 작업 폴더에서 중단되거나 실패한 사진의 편집을 이어갑니다.":"촬영 폴더의 사진을 상품별로 분류합니다. 누끼와 편집은 진행하지 않습니다.";
  if((mode.SelectedIndex==1||mode.SelectedIndex==2)&&!pngOut.Checked&&!psdOut.Checked&&!jpgOut.Checked){
   MessageBox.Show("저장 형식을 하나 이상 선택하세요.");return;
  }
  if(resume&&!File.Exists(Path.Combine(input.Text,"qa_manifest.json"))){MessageBox.Show("옷결 작업 결과 폴더를 선택하세요.");return;}
  if(!Directory.Exists(input.Text)||(!resume&&(!Directory.Exists(output.Text)||Path.GetFullPath(input.Text)==Path.GetFullPath(output.Text)))){
   MessageBox.Show("서로 다른 촬영 폴더와 결과 폴더를 선택하세요.");return;
  }
  try{
   var info=new ProcessStartInfo(py,"-Bu app/lite.py \""+Path.GetFullPath(input.Text).Replace('\\','/')+"\" \""+Path.GetFullPath(resume?input.Text:output.Text).Replace('\\','/')+"\""+(include.Checked?" --existing":""));
   if(!resume&&linkProducts.Checked){
    if(!File.Exists(catalogPath)){MessageBox.Show("상품 정보 엑셀을 다시 등록하세요.");return;}
    info.Arguments+=" --catalog \""+catalogPath+"\""+(warnTags.Checked?" --check-tags":"");
   }
   if(skipReview.Checked&&!resume)info.Arguments+=" --skip-review";
   if(fabric.Checked)info.Arguments+=" --fabric"; if(mirror.Checked)info.Arguments+=" --mirror";
   if(pins.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --pins"; if(shape.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --shape-fit"+(level.SelectedIndex==0?" --gentle":level.SelectedIndex==2?" --strong":""); if(allCuts.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --all-cuts"; 
   if(mode.SelectedIndex==1||mode.SelectedIndex==2){
    var formats=new System.Collections.Generic.List<string>();
    if(pngOut.Checked)formats.Add("png");
    if(psdOut.Checked)formats.Add("psd");
    if(jpgOut.Checked)formats.Add("jpg");
    info.Arguments+=" --formats="+string.Join(",",formats);
   }
   if(!detail.Checked&&!resume)info.Arguments+=" --baseline";
   if(mode.SelectedIndex==2)info.Arguments+=" --pace="+speed.SelectedIndex; if(resume)info.Arguments+=" --resume";
   if(mode.SelectedIndex<2)info.Arguments+=mode.SelectedIndex==0?" --sort-only":" --batch";
#if PHOTOSHOP
   info.Arguments+=" --photoshop";
#endif
   info.WorkingDirectory=root;info.UseShellExecute=false;info.CreateNoWindow=true;
   info.RedirectStandardInput=info.RedirectStandardOutput=info.RedirectStandardError=true;
   info.StandardOutputEncoding=info.StandardErrorEncoding=Encoding.UTF8;
   info.EnvironmentVariables["PYTHONUTF8"]="1";
   bool useReview=apiReview.Checked && apiReview.Enabled && mode.SelectedIndex!=0;
   if(useReview && String.IsNullOrEmpty(sessionKey)){RegisterKey();if(String.IsNullOrEmpty(sessionKey))return;}
   if(useReview)info.Arguments+=fullReview?" --precision-review --full-review":" --precision-review";
   info.EnvironmentVariables.Remove("OTGYEOL_EDIT_KEY");
  info.Arguments+=profile84==1?" --lite84":profile84==2?" --standard84":" --auto84";
  if(extra84)info.Arguments+=" --second84";
  if(qwen84)info.Arguments+=" --qwen84";
  info.EnvironmentVariables.Remove("OPENAI_API_KEY");

  job=new Process();job.StartInfo=info;
   job.OutputDataReceived+=(o,e)=>write(e.Data);job.ErrorDataReceived+=(o,e)=>write(e.Data);
   job.EnableRaisingEvents=true;
   job.Exited+=(o,e)=>BeginInvoke((Action)delegate{if(elapsed.IsRunning){elapsed.Stop();clock.Stop();displayTime();}enable(true);ScanLearning();if(job.ExitCode!=0)status.Text="작업 중단 · 아래 기록을 확인하세요.";});
   paused=false;skipBatch=!resume&&skipReview.Checked;enable(false);progress.Text="";status.Text="작업 준비 중";
   Text=caption;
   job.Start();if(useReview){job.StandardInput.WriteLine(sessionKey);job.StandardInput.Flush();}job.BeginOutputReadLine();job.BeginErrorReadLine();
   if(mode.SelectedIndex==1){edited=totalPhotos=0;editStart=0;elapsed.Restart();displayTime();clock.Start();}

  }catch(Exception e){enable(true);MessageBox.Show(e.Message);}
 }
 Label learnStatus;Button review;bool checking;
 Timer monitor=new Timer();
 async void ScanLearning(){
  if(checking||!run.Enabled||IsDisposed)return;
  checking=true;review.Enabled=false;run.Enabled=false;catalogButton.Enabled=linkProducts.Enabled=false;
  try{
   string dir=AppDomain.CurrentDomain.BaseDirectory;
   var psi=new ProcessStartInfo(Path.Combine(dir,@"runtime\python.exe"),"-Bu -X utf8 app/track65.py scan"){WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8};
   using(var child=Process.Start(psi)){string text=await child.StandardOutput.ReadToEndAsync();if(!IsDisposed)learnStatus.Text=text.Trim();}
  }catch(Exception ex){learnStatus.Text=ex.Message;}
  finally{checking=false;if(!IsDisposed){review.Enabled=true;run.Enabled=true;catalogButton.Enabled=linkProducts.Enabled=mode.SelectedIndex!=3;}}
 }
 Button settings84;
 bool fullReview=false,extra84=false,qwen84=false;
 string sessionKey="";
 CheckBox apiReview;
 Button keyButton;
 Label keyHint;
 void ReviewControls(bool idle){
  if(apiReview==null)return;
  bool allowed=mode.SelectedIndex!=0 && (mode.SelectedIndex==3 || !skipReview.Checked);
  if(!allowed)apiReview.Checked=false;
  apiReview.Enabled=idle && allowed;
  keyButton.Enabled=idle;
  keyButton.Text=sessionKey.Length==0?"API 키 등록":"API 키 변경 · 해제";
  keyHint.Text=(sessionKey.Length==0?"키 미등록":"키 등록됨")+"  ·  "+(apiReview.Checked?(fullReview?"GPT-5.4 전송":"mini · 결과컷 전송"):"OpenAI 전송 안 함");
 }
 void RegisterKey(){
  using(var dlg=new Form()){
   dlg.Text="OpenAI 검수 키";dlg.Font=Font;dlg.ClientSize=new Size(516,205);
   dlg.StartPosition=FormStartPosition.CenterParent;dlg.FormBorderStyle=FormBorderStyle.FixedDialog;
   dlg.MaximizeBox=dlg.MinimizeBox=false;
   var entry=new TextBox{UseSystemPasswordChar=true,Left=20,Top=93,Width=475,MaxLength=512};
   var save=new Button{Text="등록",Left=276,Top=145,Width=105,Height=37,DialogResult=DialogResult.OK};
   var cancel=new Button{Text="취소",Left=391,Top=145,Width=105,Height=37,DialogResult=DialogResult.Cancel};
   var clear=new Button{Text="등록 해제",Left=20,Top=145,Width=120,Height=37,Enabled=sessionKey.Length>0,DialogResult=DialogResult.No};
   dlg.Controls.AddRange(new Control[]{entry,save,cancel,clear,new Label{Left=20,Top=16,Width=478,Height=72,Text="키는 프로그램을 닫으면 지워집니다. 등록 시 전송은 없습니다.\r\nAPI 정밀검수를 체크하면 편집한 컷의 결과와 부위별 확대본을\r\nOpenAI에 보내 검수합니다. 사용량에 따라 비용이 발생합니다."}});
   dlg.AcceptButton=save;dlg.CancelButton=cancel;
   DialogResult result=dlg.ShowDialog(this);
   if(result==DialogResult.No){sessionKey="";apiReview.Checked=false;}
   if(result==DialogResult.OK){
    var token=entry.Text.Trim();
    if(!System.Text.RegularExpressions.Regex.IsMatch(token,@"\Ask-[A-Za-z0-9_-]{12,509}\z")){
     MessageBox.Show("sk-로 시작하는 OpenAI 키를 확인하세요. 등록 상태는 변경되지 않았습니다.");return;
    }
    sessionKey=token;
   }
   entry.Clear();ReviewControls(run.Enabled);
  }
 }
 int profile84=0;
 void Configure84(){
  using(var box=new Form()){
   box.Text="옷결 9.3.0 · 처리 설정";box.Font=Font;box.ClientSize=new Size(536,348);box.StartPosition=FormStartPosition.CenterParent;
   box.FormBorderStyle=FormBorderStyle.FixedDialog;box.MaximizeBox=false;
   var profiles=new ComboBox{Left=20,Top=50,Width=494,DropDownStyle=ComboBoxStyle.DropDownList};
   profiles.Items.AddRange(new object[]{"자동 감지 · RAM 32GB 및 VRAM 8GB급부터 표준형","일반형 · CPU / FashionSigLIP","표준형 · GPU / FashionSigLIP + SigLIP 2"});
   profiles.SelectedIndex=profile84;
   var extra=new CheckBox{Left=20,Top=89,Width=495,Height=30,Text="일반형에서도 SigLIP 2 추가 사용 (처리 시간 증가)",Checked=extra84};
   var q=new CheckBox{Left=20,Top=125,Width=495,Height=30,Text="표준형에서 애매한 컷을 로컬 Qwen으로 확인",Checked=qwen84};
   var full=new CheckBox{Left=20,Top=239,Width=495,Height=36,Text="API 검수에 GPT-5.4 사용 (기본 mini보다 비용 높음)",Checked=fullReview};
   box.Controls.Add(full);
   var done=new Button{Text="적용",Left=280,Top=294,Width=110,Height=38,DialogResult=DialogResult.OK};
   var cancel=new Button{Text="취소",Left=400,Top=294,Width=110,Height=38,DialogResult=DialogResult.Cancel};
   box.Controls.AddRange(new Control[]{profiles,extra,q,done,cancel,
    new Label{Text="분류 방식",Left=20,Top=15,Width=485,Height=27},
    new Label{Text="선택 기능 · Ollama에 qwen3-vl:4b 설치 필요",Left=40,Top=158,Width=478,Height=28},
    new Label{Text="누끼 및 편집은 항상 로컬에서 실행합니다.",Left=20,Top=201,Width=480,Height=28}});
   box.CancelButton=cancel;
   if(box.ShowDialog(this)!=DialogResult.OK)return;
   fullReview=full.Checked;ReviewControls(run.Enabled);extra84=extra.Checked;qwen84=q.Checked;profile84=profiles.SelectedIndex;
   settings84.Text=new[]{"자동 감지","일반형","표준형"}[profile84]+" · 로컬 설정";
  }
 }

 Tether(){
#if PHOTOSHOP
  Text="옷결 9.3.0 데뮤즈 Photoshop | 촬영 에이전트";Font=new Font("Malgun Gothic",10);
#else
  Text="옷결 9.3.0  |  촬영 · 상품 검수";Font=new Font("Malgun Gothic",10);
#endif
  BackColor=Color.White;ClientSize=new Size(760,680);FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
  var symbol=(Label)add(new Label(),"",23,9,38,41);
  symbol.BackColor=Ink;
  using(var data=new MemoryStream(Convert.FromBase64String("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")))
  using(var image=Image.FromStream(data))symbol.Image=new Bitmap(image);
  var shirtImage=symbol.Image;
  symbol.Disposed+=(sender,args)=>shirtImage.Dispose();
  // Noto Serif KR Bold (700), 26 px. Embedded wordmark keeps the logo consistent on other PCs.
  var brand=(Label)add(new Label(),"",68,9,64,42);
  brand.BackColor=Ink;brand.ForeColor=Paper;brand.AccessibleName="옷결";
  using(var data=new MemoryStream(Convert.FromBase64String("iVBORw0KGgoAAAANSUhEUgAAAEAAAAAqCAYAAAADBl3iAAAEcElEQVR4nOWYa4hWVRSGn2/PjDqJOIFp6o+UFM0assg0CAYkUlDykqNSEpNSA/ojM6LCyw8JIfCCSIXiHad+KF5+JEWk4AWiQspSZyjDvGCheJlsanTGkQXvjs3h0znnfN98KueFDee6L2ut/a537dzJxu/IMhwZhyPjcGQcjozDkXE4Mg7H/Y9c1g1wEGgGjgAbgZlJjOIKHPxp4FOgCfgb+Af4DVgPjKY0+BA4AzwFvA58DoyM+3OuACVoA38QGNEMcBPorfsOYBXwTsz+xsiT/6rPMrVuQIX6nQY8C6wBtmgMw4PAn/rWMAI4EWfQctLhDWChrv8AXgMO6N4muA0YCiwATmnCnWEeMCvm+JuAowp7w2XgRmAAu+7SCDgmKxteAL6JvLfw/1bXZoDBMfudAdTJe78DLcB1oE2h7XEiGB8tvDW4H6qt2GUGaAEqdf0QcDHyvodCGYWphXA76TEF2Bl5dl1kV56H9GIbwKWc0Mng+pk878NnpwpcvBn6o+B+B7BZBj6k+4a0nbuU/xm5eRjjv6i+zBM1wNbg/QoKwzJ51Id+ndjeiG8sMF3cYRkoMcpTTsry7SAR4UDgq4B4LNx96C8HPiY9pgJv6foqUBss1GeAfLBs1KUGMCwBdgH18oT3kjfQWqCQ05aRSnUWVdeA8UA/YBFwRdvKiQAfAHoG/14qhQ6IwnukVSRYCJ4A9gN9lOImSfH11PaaGhk3TIEWKVX3sxQepbTaR+l2lBaPwv9lYALwvHjA1tBdapRAGxRlC/RTyjOVlwYVigYL0cfluRbl+OPA4UiGqFXYG/NvAN6+zdh78zwzQTYM+KKYBlgGzNYkmiVIQpQFzaO7tkFFjKJkPrBaCzbCnKv8bbyyL8lCgDelSRqLaYB6iRzzRK/gue2z/yRGWrQHL8qb7WLh9jytQ2NWykDeW7uBR4E52uNm6GrgEeCsxkIGdUErU3/dVBD1T2qAXEwStMmNA34AftGi/+8DGACcIz0elgHbIupvR0qeqtY8S5IFpgHbxdZfqlD5muLARM46VYIdGqNVEeejzDsoRI9IbdDlaXChymMPq81/LEbHCuu+Ynm/FaJ4Cdij64YEVSWFCKEQIyJsHKsWj4nzaneC1wCGn5J0nitCBLySpxiZHHgkLUz5fSIOsMJnOPCzMlJZQIIVSn/eCE36tiQRMFF7Pgpj9dMiskTCJIDxyXM66fFoEA+EmaUtcn+hVBHwqjS/P4yol4ipUYU4RN99r7Y4iUYP0BHJFn91wv5VMsKvccrwXAoD2IJX6ggLKbo6LdLD8vxS6QcvkhpVNHW2n6NoDjRIa54877VBZSQbrIxzHukSTqZG7D5Peft9VW3h4tGefVcHnXZ2h/blZyTH4iCsTWU+qVYtef2YKtEBqhWuqVqMlYVyCSJgrmr7owr99TEPIYyk3lOqbEpyZH0bZ8Wu9YttgCrl5LQprrciw+TzPYPyBN9eUUsLqx/uOTgyDkfG4cg4HBmHI+NwZBzubk/gbuMWebYeq8PYDlYAAAAASUVORK5CYII=")))
  using(var logo=Image.FromStream(data))brand.Image=new Bitmap(logo);
  var wordmark=brand.Image;
  brand.Disposed+=(sender,args)=>wordmark.Dispose();
  var title=add(new Label(),"촬영 · 상품 편집",146,21,164,30);title.BackColor=Ink;title.ForeColor=Paper;
  fabric=(CheckBox)add(new Tick(),"목 원단 후보·옷걸이 재검사",26,574,310,32);fabric.Checked=true;
  mirror=(CheckBox)add(new Tick(),"어깨 교정 · 비대칭 디자인 보호",345,574,390,32);mirror.Checked=true;
  pins=(CheckBox)add(new Tick(),"핀 자동 삭제 (선택)",26,61,180,32);pins.Checked=true; add(level,"",338,65,78,32);level.DropDownStyle=ComboBoxStyle.DropDownList;level.Items.AddRange(new object[]{"약","중","강"});level.SelectedIndex=1; shape=(CheckBox)add(new Tick(),"누끼 전 대칭",211,61,126,32);shape.Checked=true;shape.CheckedChanged+=(o,e)=>level.Enabled=shape.Checked&&shape.Enabled; add(speed,"",540,62,192,32); speed.DropDownStyle=ComboBoxStyle.DropDownList; speed.Items.AddRange(new object[]{"자동 (촬영 감지)","촬영 우선","균형","고속 편집"});speed.SelectedIndex=0;
  sourceLabel=(Label)add(new Label(),"촬영 폴더",26,113,95,30);
  targetLabel=(Label)add(new Label(),"결과 폴더",26,161,95,30);
  input=(TextBox)add(new TextBox(),"",124,110,496,32);
  output=(TextBox)add(new TextBox(),"",124,158,496,32);
  first=button("선택",634,104,98,delegate{browse(input);});
  second=button("선택",634,152,98,delegate{browse(output);});
  pngOut=(CheckBox)add(new Tick(),"PNG 생성",434,14,104,32);pngOut.Checked=true;
  psdOut=(CheckBox)add(new Tick(),"PSD 생성",539,14,104,32);psdOut.Checked=true;
  jpgOut=(CheckBox)add(new Tick(),"JPG 생성",644,14,104,32);
  var formatHelp=new ToolTip();
  formatHelp.SetToolTip(pngOut,"투명 배경 PNG를 저장합니다.");
  formatHelp.SetToolTip(psdOut,"포토샵 편집용 PSD를 저장합니다.");
  formatHelp.SetToolTip(jpgOut,"흰 배경 JPG로 저장합니다. 투명도는 지원하지 않습니다.");
  detail=(CheckBox)add(new Tick(),"상세 보정",327,14,106,32);detail.Checked=true;
  include=(CheckBox)add(new Tick(),"기존 사진 포함",269,200,135,32); allCuts=(CheckBox)add(new Tick(),"모든 제품 누끼 따기",405,200,165,32);
  button("결과 폴더 열기",570,199,162,delegate{if(Directory.Exists(mode.SelectedIndex==3?input.Text:output.Text))Process.Start(Path.GetFullPath(mode.SelectedIndex==3?input.Text:output.Text));});
  run=button("감시 시작",26,252,210,start);
  finish=button("현재 제품 마감",247,252,230,delegate{send("finish");});
  stop=button("촬영 종료 및 저장",488,252,244,delegate{stopChoice();});
  progress=(Label)add(new Label(),"",26,530,712,32); status=(Label)add(new Label(),"대기 중",26,308,706,30);status.ForeColor=Fire;status.AutoEllipsis=true;
  log=new TextBox();log.HandleCreated+=(o,e)=>{if(!SystemInformation.HighContrast)SetWindowTheme(log.Handle,"DarkMode_Explorer",null);};log.Multiline=true;log.ReadOnly=true;log.ScrollBars=ScrollBars.Vertical;log.BackColor=Color.WhiteSmoke;
  add(log,"",26,391,706,126);
  apiReview=(CheckBox)add(new Tick(),"API 정밀검수 (유료)",26,342,208,36);
  keyButton=button("API 키 등록",563,341,169,delegate{RegisterKey();});
  keyHint=(Label)add(new Label(),"",233,348,328,32);
  keyHint.AutoEllipsis=true;
  apiReview.CheckedChanged+=(o,e)=>ReviewControls(run.Enabled);
  FormClosed+=(o,e)=>{sessionKey="";skuTip.Dispose();};
  progress.Text="파일 저장 후 자동 검수합니다. 검수 제외를 선택하면 저장 후 종료합니다.";
  add(mode,"",26,202,232,32);
  mode.DropDownStyle=ComboBoxStyle.DropDownList;
  mode.Items.AddRange(new object[]{"기존 사진 · 분류만","기존 사진 · 분류 + 누끼·편집","실시간 촬영 감시","중단·실패 작업 이어하기"});
  skipReview=(CheckBox)add(new Tick(),"검수 제외",545,63,160,32);
  mode.SelectedIndexChanged+=(o,e)=>{enable(true);status.Text=mode.SelectedIndex==3?"qa_manifest.json이 있는 옷결 작업 폴더를 선택하세요.":"대기 중";progress.Text=mode.SelectedIndex==0?"상품별 분류 결과를 결과 폴더에 저장합니다.":mode.SelectedIndex==3?"기존 작업 폴더에 저장합니다.":skipReview.Checked?"검수 제외 · 파일 저장 후 종료합니다.":"파일 저장 후 자동 검수합니다. 검수 제외를 선택하면 저장 후 종료합니다.";};
  ClientSize=new Size(760,732);
  learnStatus=(Label)add(new Label(),"",26,675,706,38);
  attention=button("확인 필요 사진 보기",26,622,226,delegate{if(Directory.Exists(attentionFolder))Process.Start(attentionFolder);});
  attention.Enabled=false;
  training=button("학습센터",506,622,226,delegate{
   if(!run.Enabled||checking)return;
   checking=true;
   try{using(var panel=new Training68(AppDomain.CurrentDomain.BaseDirectory))panel.ShowDialog(this);}
   finally{checking=false;ScanLearning();}
  });
  learnStatus.AutoEllipsis=true;
  review=button("매무새 열기",266,622,226,delegate{
   string report=Path.Combine(jobFolder,"편집결과.html");
   if(!File.Exists(report))report=Path.Combine(jobFolder,"검수센터.html");
   if(jobFolder.Length>0&&File.Exists(report)){OpenCenter(report);return;}
   
   using(var dialog=new OpenFileDialog{Filter="편집 결과 또는 검수 문서|편집결과.html;검수센터.html",Title="매무새 · 기존 작업의 검수 문서를 선택하세요"}){
    if(dialog.ShowDialog(this)==DialogResult.OK)OpenCenter(dialog.FileName);
   }
  });
  learnStatus.Width=411;settings84=button("자동 감지 · 로컬 설정",450,675,282,delegate{Configure84();});caption=Text;clock.Interval=1000;clock.Tick+=(o,e)=>displayTime();monitor.Interval=30000;monitor.Tick+=(o,e)=>ScanLearning();
  skipReview.CheckedChanged+=(o,e)=>{ReviewControls(run.Enabled);if(run.Enabled)progress.Text=skipReview.Checked?"검수 제외 · 파일 저장 후 종료합니다.":"파일 저장 후 자동 검수합니다.";};
  Shown+=(o,e)=>{monitor.Start();ScanLearning();};
  skuRow();theme();mode.SelectedIndex=1;
  FormClosing+=(o,e)=>{if(!run.Enabled&&!checking){e.Cancel=true;MessageBox.Show("먼저 중단 또는 촬영 종료를 선택하고 작업이 끝나면 닫아 주세요.");}};
 }
 [STAThread] static void Main(){
  Application.EnableVisualStyles();
  string root=AppDomain.CurrentDomain.BaseDirectory;
  string shared=Path.Combine(root,"..","옷결_공용");
  if(Directory.Exists(Path.Combine(shared,"learning"))){
   try{Directory.CreateDirectory(Path.Combine(shared,"models"));if(!FirstRun.Ensure(shared))return;}
   catch(Exception ex){MessageBox.Show("모델 폴더 준비 실패 · "+ex.Message);return;}
  }
  if(!Directory.Exists(Path.Combine(shared,"models")) || !File.Exists(Path.Combine(shared,"learning","list.json"))){
   MessageBox.Show("옷결_공용 폴더에서 모델과 학습 목록을 찾을 수 없습니다. 프로그램 폴더 옆에 기존 공용 폴더를 두세요.");return;
  }
  try{
   var info=new ProcessStartInfo(Path.Combine(root,"runtime","python.exe"),"-B -X utf8 app/transfer.py"){
    WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false,RedirectStandardError=true,StandardErrorEncoding=Encoding.UTF8};
   using(var proc=Process.Start(info)){
    string error=proc.StandardError.ReadToEnd();
    proc.WaitForExit();
    if(proc.ExitCode!=0)throw new Exception(error);
   }
  }catch(Exception ex){MessageBox.Show("압축을 모두 풀고 쓰기 가능한 폴더에서 실행하세요. "+ex.Message);return;}
  Application.Run(new Tether());
 }
}















