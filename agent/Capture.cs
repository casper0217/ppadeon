using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
class Tether:Form {
 ComboBox mode=new ComboBox();
 Process job;
 TextBox input,output,log;
 CheckBox include;
 Button run,finish,stop,first,second;
 Label status;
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
  input.Enabled=output.Enabled=first.Enabled=second.Enabled=include.Enabled=run.Enabled=idle;
  mode.Enabled=idle;
  include.Visible=mode.SelectedIndex==2;
  finish.Enabled=!idle && mode.SelectedIndex==2;
  stop.Enabled=!idle;
  stop.Text=mode.SelectedIndex==2?"촬영 종료 및 저장":"분석 중단 및 저장";
  run.Text=mode.SelectedIndex==0?"분류 시작":mode.SelectedIndex==1?"일괄 편집 시작":"감시 시작";
 }
 void write(string line){
  if(line==null||IsDisposed)return;
  BeginInvoke((Action)delegate{log.AppendText(line+Environment.NewLine);status.Text=line;});
 }
 void send(string s){
  try{job.StandardInput.WriteLine(s);job.StandardInput.Flush();}
  catch(Exception e){write(e.Message);}
 }
 void start(object sender,EventArgs args){
  string root=Path.GetDirectoryName(typeof(Tether).Assembly.Location);
  string py=Path.Combine(root,@"runtime\python.exe");
  if(!File.Exists(py))py=Path.Combine(root,@".venv\Scripts\python.exe");
  if(!Directory.Exists(input.Text)||!Directory.Exists(output.Text)||Path.GetFullPath(input.Text)==Path.GetFullPath(output.Text)){
   MessageBox.Show("서로 다른 촬영 폴더와 결과 폴더를 선택하세요.");return;
  }
  try{
   var info=new ProcessStartInfo(py,"-B app/tether.py \""+Path.GetFullPath(input.Text).Replace('\\','/')+"\" \""+Path.GetFullPath(output.Text).Replace('\\','/')+"\""+(include.Checked?" --existing":""));
   if(mode.SelectedIndex<2)info.Arguments+=mode.SelectedIndex==0?" --sort-only":" --batch";
#if PHOTOSHOP
   info.Arguments+=" --photoshop";
#endif
   info.WorkingDirectory=root;info.UseShellExecute=false;info.CreateNoWindow=true;
   info.RedirectStandardInput=info.RedirectStandardOutput=info.RedirectStandardError=true;
   info.StandardOutputEncoding=info.StandardErrorEncoding=Encoding.UTF8;
   info.EnvironmentVariables["PYTHONUTF8"]="1";
   job=new Process();job.StartInfo=info;
   job.OutputDataReceived+=(o,e)=>write(e.Data);job.ErrorDataReceived+=(o,e)=>write(e.Data);
   job.EnableRaisingEvents=true;
   job.Exited+=(o,e)=>BeginInvoke((Action)delegate{enable(true);if(job.ExitCode!=0)status.Text="작업 중단 · 아래 기록을 확인하세요.";});
   enable(false);status.Text="작업 준비 중";
   job.Start();job.BeginOutputReadLine();job.BeginErrorReadLine();
  }catch(Exception e){enable(true);MessageBox.Show(e.Message);}
 }
 Tether(){
#if PHOTOSHOP
  Text="옷결 5.8.2 계측 Photoshop | 촬영 에이전트 · 시험판";Font=new Font("Malgun Gothic",10);
#else
  Text="옷결 5.8.2 계측  |  촬영 에이전트 · 시험판";Font=new Font("Malgun Gothic",10);
#endif
  BackColor=Color.White;ClientSize=new Size(760,575);FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
  add(new Label(),"옷결   /   촬영 및 일괄 분류",24,19,470,42).Font=new Font(Font.FontFamily,18,FontStyle.Bold);
  add(new Label(),"밝은 배경판 · 정면 전체 컷부터 촬영하세요. 세부 컷은 현재 제품에 포함됩니다.",26,66,710,28);
  add(new Label(),"촬영 폴더",26,113,95,30);
  add(new Label(),"결과 폴더",26,161,95,30);
  input=(TextBox)add(new TextBox(),"",124,110,496,32);
  output=(TextBox)add(new TextBox(),"",124,158,496,32);
  first=button("선택",634,104,98,delegate{browse(input);});
  second=button("선택",634,152,98,delegate{browse(output);});
  include=(CheckBox)add(new CheckBox(),"기존 사진 포함",267,200,300,32);
  button("결과 폴더 열기",570,199,162,delegate{if(Directory.Exists(output.Text))Process.Start(Path.GetFullPath(output.Text));});
  run=button("감시 시작",26,252,210,start);
  finish=button("현재 제품 마감",247,252,230,delegate{send("finish");});
  stop=button("촬영 종료 및 저장",488,252,244,delegate{send("stop");finish.Enabled=stop.Enabled=false;status.Text="저장 중 · 잠시 기다려 주세요.";});
  status=(Label)add(new Label(),"대기 중",26,308,706,30);status.ForeColor=green;status.AutoEllipsis=true;
  log=new TextBox();log.Multiline=true;log.ReadOnly=true;log.ScrollBars=ScrollBars.Vertical;log.BackColor=Color.WhiteSmoke;
  add(log,"",26,342,706,175);
  add(new Label(),"분류검토.html → 분류수정.csv를 같은 폴더에 저장 → 해당 폴더로 일괄 편집",26,532,720,30);
  add(mode,"",26,202,232,32);
  mode.DropDownStyle=ComboBoxStyle.DropDownList;
  mode.Items.AddRange(new object[]{"기존 사진 · 분류만","기존 사진 · 분류 + 누끼 + JPG","실시간 촬영 감시"});
  mode.SelectedIndexChanged+=(o,e)=>enable(true);
  mode.SelectedIndex=0;
  FormClosing+=(o,e)=>{if(!run.Enabled){e.Cancel=true;MessageBox.Show("촬영 종료 및 저장 후 작업이 끝나면 닫아 주세요.");}};
 }
 [STAThread] static void Main(){Application.EnableVisualStyles();Application.Run(new Tether());}
}
