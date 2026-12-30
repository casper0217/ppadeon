using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
class Tether:Form {
 CheckBox skipReview;
 string jobFolder="",attentionFolder="";
 Button attention,training;

 ComboBox level=new ComboBox(); ComboBox speed=new ComboBox(); ComboBox mode=new ComboBox();
 Process job;
 TextBox input,output,log;
 CheckBox fabric,mirror,pins,shape,include,detail,fast,allCuts;
 Button run,finish,stop,first,second;
 Label progress,status,sourceLabel,targetLabel;
 Color green=Color.FromArgb(14,99,82);
 Control add(Control a,string text,int x,int y,int w,int h){
  a.Text=text;a.SetBounds(x,y,w,h);Controls.Add(a);return a;
 }
 Button button(string title,int x,int y,int w,EventHandler action){
  Button b=(Button)add(new Button(),title,x,y,w,38);
  b.FlatStyle=FlatStyle.Flat;b.FlatAppearance.BorderSize=0;b.BackColor=green;b.ForeColor=Color.White;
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
  sourceLabel.Text=resume?"작업 폴더":"촬영 폴더";
  output.Enabled=second.Enabled=idle&&!resume;
  targetLabel.Text=resume?"기존 위치":"결과 폴더";
  output.Visible=second.Visible=targetLabel.Visible=!resume;
  if(idle && resume && job==null)status.Text="qa_manifest.json이 있는 옷결_날짜_시간 폴더를 선택하세요.";
  detail.Enabled=fast.Enabled=idle;
  fast.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
  detail.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
  allCuts.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;allCuts.Enabled=idle;
  include.Visible=mode.SelectedIndex==2;
  if(skipReview!=null){
   skipReview.Visible=mode.SelectedIndex==1||mode.SelectedIndex==2;
   skipReview.SetBounds(545,63,115,32);
   if(mode.SelectedIndex==2){speed.SetBounds(653,62,95,32);}
   else allCuts.SetBounds(405,200,165,32);
  }
  ReviewControls(idle);
  finish.Enabled=!idle && mode.SelectedIndex==2;
  stop.Enabled=!idle;
  stop.Text=mode.SelectedIndex==2?"촬영 종료 및 저장":mode.SelectedIndex==0?"분류 중단":"현재 장 후 중단";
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
   if(line.StartsWith("작업 위치 · ")){jobFolder=line.Substring("작업 위치 · ".Length);attentionFolder="";attention.Enabled=false;return;}
   if(line.StartsWith("검토 위치 · ")){attentionFolder=line.Substring("검토 위치 · ".Length);attention.Enabled=Directory.Exists(attentionFolder);return;}
   if(line.StartsWith("작업 요약 · "))progress.Text=line.Substring("작업 요약 · ".Length);
   if(log.TextLength>64000)log.Text=log.Text.Substring(32000);log.AppendText(line+Environment.NewLine);if(line.StartsWith("파일 저장 ") && line.Contains(" · 대기 "))progress.Text=line;else status.Text=line;});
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
  if(resume&&!File.Exists(Path.Combine(input.Text,"qa_manifest.json"))){MessageBox.Show("옷결 작업 결과 폴더를 선택하세요.");return;}
  if(!Directory.Exists(input.Text)||(!resume&&(!Directory.Exists(output.Text)||Path.GetFullPath(input.Text)==Path.GetFullPath(output.Text)))){
   MessageBox.Show("서로 다른 촬영 폴더와 결과 폴더를 선택하세요.");return;
  }
  try{
   var info=new ProcessStartInfo(py,"-Bu app/lite.py \""+Path.GetFullPath(input.Text).Replace('\\','/')+"\" \""+Path.GetFullPath(resume?input.Text:output.Text).Replace('\\','/')+"\""+(include.Checked?" --existing":""));
   if(skipReview.Checked&&!resume)info.Arguments+=" --skip-review";
   if(fabric.Checked)info.Arguments+=" --fabric"; if(mirror.Checked)info.Arguments+=" --mirror";
   if(pins.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --pins"; if(shape.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --shape-fit"+(level.SelectedIndex==0?" --gentle":level.SelectedIndex==2?" --strong":""); if(allCuts.Checked&&(mode.SelectedIndex==1||mode.SelectedIndex==2))info.Arguments+=" --all-cuts"; if(fast.Checked&&!resume)info.Arguments+=" --fast-png";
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
   enable(false);progress.Text="";status.Text="작업 준비 중";
   Text=caption;
   job.Start();if(useReview){job.StandardInput.WriteLine(sessionKey);job.StandardInput.Flush();}job.BeginOutputReadLine();job.BeginErrorReadLine();
   if(mode.SelectedIndex==1){edited=totalPhotos=0;editStart=0;elapsed.Restart();displayTime();clock.Start();}

  }catch(Exception e){enable(true);MessageBox.Show(e.Message);}
 }
 Label learnStatus;Button review;bool checking;
 Timer monitor=new Timer();
 async void ScanLearning(){
  if(checking||!run.Enabled||IsDisposed)return;
  checking=true;review.Enabled=false;run.Enabled=false;
  try{
   string dir=AppDomain.CurrentDomain.BaseDirectory;
   var psi=new ProcessStartInfo(Path.Combine(dir,@"runtime\python.exe"),"-Bu -X utf8 app/track65.py scan"){WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,StandardOutputEncoding=Encoding.UTF8};
   using(var child=Process.Start(psi)){string text=await child.StandardOutput.ReadToEndAsync();if(!IsDisposed)learnStatus.Text=text.Trim();}
  }catch(Exception ex){learnStatus.Text=ex.Message;}
  finally{checking=false;if(!IsDisposed){review.Enabled=true;run.Enabled=true;}}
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
   box.Text="옷결 9.2.1 · 처리 설정";box.Font=Font;box.ClientSize=new Size(536,348);box.StartPosition=FormStartPosition.CenterParent;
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
  Text="옷결 9.2.1 데뮤즈 Photoshop | 촬영 에이전트 · 시험판";Font=new Font("Malgun Gothic",10);
#else
  Text="옷결 9.2.1  |  촬영 · 상품 검수 시험판";Font=new Font("Malgun Gothic",10);
#endif
  BackColor=Color.White;ClientSize=new Size(760,680);FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
  add(new Label(),"옷결   /   촬영 및 일괄 분류",24,19,336,42).Font=new Font(Font.FontFamily,18,FontStyle.Bold);
  fabric=(CheckBox)add(new CheckBox(),"목 원단 후보·옷걸이 재검사",26,574,310,32);fabric.Checked=true;
  mirror=(CheckBox)add(new CheckBox(),"어깨 교정 · 비대칭 디자인 보호",345,574,390,32);mirror.Checked=true;
  pins=(CheckBox)add(new CheckBox(),"핀 자동 삭제 (선택)",26,61,242,32);pins.Checked=true; add(level,"",425,62,102,32);level.DropDownStyle=ComboBoxStyle.DropDownList;level.Items.AddRange(new object[]{"약","중","강"});level.SelectedIndex=1; shape=(CheckBox)add(new CheckBox(),"누끼 전 대칭",271,61,148,32);shape.Checked=true;shape.CheckedChanged+=(o,e)=>level.Enabled=shape.Checked&&shape.Enabled; add(speed,"",540,62,192,32); speed.DropDownStyle=ComboBoxStyle.DropDownList; speed.Items.AddRange(new object[]{"자동 (촬영 감지)","촬영 우선","균형","고속 편집"});speed.SelectedIndex=0;
  sourceLabel=(Label)add(new Label(),"촬영 폴더",26,113,95,30);
  targetLabel=(Label)add(new Label(),"결과 폴더",26,161,95,30);
  input=(TextBox)add(new TextBox(),"",124,110,496,32);
  output=(TextBox)add(new TextBox(),"",124,158,496,32);
  first=button("선택",634,104,98,delegate{browse(input);});
  second=button("선택",634,152,98,delegate{browse(output);});
  fast=(CheckBox)add(new CheckBox(),"빠른 PNG (용량 증가)",545,23,210,32);
  detail=(CheckBox)add(new CheckBox(),"상세 보정",373,23,166,32);detail.Checked=true;
  include=(CheckBox)add(new CheckBox(),"기존 사진 포함",260,200,144,32); allCuts=(CheckBox)add(new CheckBox(),"모든 제품 누끼 따기",405,200,165,32);
  button("결과 폴더 열기",570,199,162,delegate{if(Directory.Exists(mode.SelectedIndex==3?input.Text:output.Text))Process.Start(Path.GetFullPath(mode.SelectedIndex==3?input.Text:output.Text));});
  run=button("감시 시작",26,252,210,start);
  finish=button("현재 제품 마감",247,252,230,delegate{send("finish");});
  stop=button("촬영 종료 및 저장",488,252,244,delegate{send("stop");finish.Enabled=stop.Enabled=false;status.Text="저장 중 · 잠시 기다려 주세요.";});
  progress=(Label)add(new Label(),"",26,530,712,32); status=(Label)add(new Label(),"대기 중",26,308,706,30);status.ForeColor=green;status.AutoEllipsis=true;
  log=new TextBox();log.Multiline=true;log.ReadOnly=true;log.ScrollBars=ScrollBars.Vertical;log.BackColor=Color.WhiteSmoke;
  add(log,"",26,391,706,126);
  apiReview=(CheckBox)add(new CheckBox(),"API 정밀검수 (유료)",26,342,208,36);
  keyButton=button("API 키 등록",563,341,169,delegate{RegisterKey();});
  keyHint=(Label)add(new Label(),"",233,348,328,32);
  keyHint.AutoEllipsis=true;
  apiReview.CheckedChanged+=(o,e)=>ReviewControls(run.Enabled);
  FormClosed+=(o,e)=>{sessionKey="";};
  progress.Text="파일 저장 후 자동 검수합니다. 검수 제외를 선택하면 저장 후 종료합니다.";
  add(mode,"",26,202,232,32);
  mode.DropDownStyle=ComboBoxStyle.DropDownList;
  mode.Items.AddRange(new object[]{"기존 사진 · 분류만","기존 사진 · 분류 + 누끼·편집 (PNG·PSD)","실시간 촬영 감시","중단·실패 작업 이어하기"});
  skipReview=(CheckBox)add(new CheckBox(),"검수 제외",545,63,160,32);
  mode.SelectedIndexChanged+=(o,e)=>enable(true);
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
  review=button("검수 결과",266,622,226,delegate{
   string report=Path.Combine(jobFolder,"검수센터.html");
   if(jobFolder.Length>0&&File.Exists(report)){Process.Start(report);return;}
   if(jobFolder.Length>0){MessageBox.Show("이 작업에는 검수 결과가 없습니다.");return;}
   using(var dialog=new OpenFileDialog{Filter="검수센터|검수센터.html",Title="기존 작업의 검수센터를 선택하세요"}){
    if(dialog.ShowDialog(this)==DialogResult.OK)Process.Start(dialog.FileName);
   }
  });
  learnStatus.Width=411;settings84=button("자동 감지 · 로컬 설정",450,675,282,delegate{Configure84();});caption=Text;clock.Interval=1000;clock.Tick+=(o,e)=>displayTime();monitor.Interval=30000;monitor.Tick+=(o,e)=>ScanLearning();
  skipReview.CheckedChanged+=(o,e)=>{ReviewControls(run.Enabled);if(run.Enabled)progress.Text=skipReview.Checked?"검수 제외 · 파일 저장 후 종료합니다.":"파일 저장 후 자동 검수합니다.";};
  Shown+=(o,e)=>{monitor.Start();ScanLearning();};
  mode.SelectedIndex=1;
  FormClosing+=(o,e)=>{if(!run.Enabled&&!checking){e.Cancel=true;MessageBox.Show("촬영 종료 및 저장 후 작업이 끝나면 닫아 주세요.");}};
 }
 [STAThread] static void Main(){
  Application.EnableVisualStyles();
  string root=AppDomain.CurrentDomain.BaseDirectory;
  string shared=Path.Combine(root,"..","옷결_공용");
  if(!Directory.Exists(Path.Combine(shared,"models")) || !File.Exists(Path.Combine(shared,"learning","list.json"))){
   MessageBox.Show("옷결_공용 폴더에서 모델과 학습 목록을 찾을 수 없습니다. 프로그램 폴더 옆에 기존 공용 폴더를 두세요.");return;
  }
  try{
   if(!FirstRun.Ensure(shared))return; var info=new ProcessStartInfo(Path.Combine(root,"runtime","python.exe"),"-B -X utf8 app/transfer.py"){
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






