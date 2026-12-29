using System;
using System.IO;
using System.Drawing;
using System.Windows.Forms;
using System.Net.Http;
using System.Web.Script.Serialization;
using System.Diagnostics;
class Editor:Form {
 const string model="gpt-image-2.5-sunburst";
 static string folder=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"편집결과");
 static JavaScriptSerializer json=new JavaScriptSerializer{MaxJsonLength=160000000};
 static string Key(){
 string k=Environment.GetEnvironmentVariable("OPENAI_API_KEY");
 if(!String.IsNullOrWhiteSpace(k))return k.Trim();
 foreach(var line in File.ReadLines(@"C:\workspace\.env")){
 var a=line.Split(new char[]{'='},2);
 if(a.Length==2 && a[0].Trim()=="OPENAI_API_KEY")return a[1].Trim().Trim('"',(char)39);
 }return "";
 }
 static MultipartFormDataContent Build(byte[] png,string text,string quality){
 var m=new MultipartFormDataContent();
 m.Add(new StringContent(model),"model");m.Add(new StringContent(text),"prompt");
 m.Add(new StringContent(quality),"quality");m.Add(new StringContent("auto"),"size");
 m.Add(new StringContent("png"),"output_format");
 var b=new ByteArrayContent(png);b.Headers.ContentType=new System.Net.Http.Headers.MediaTypeHeaderValue("image/png");m.Add(b,"image","input.png");return m;
 }
 public class Result {public Item[] data{get;set;}public object usage{get;set;}}
 public class Item {public string b64_json{get;set;}}
 static string Save(string response,string stem){
 var data=json.Deserialize<Result>(response);
 byte[] bytes=Convert.FromBase64String(data.data[0].b64_json);
 using(var ms=new MemoryStream(bytes))using(var im=new Bitmap(ms)){if(im.Width<1)throw new InvalidDataException();}
 Directory.CreateDirectory(folder);
 string path=Path.Combine(folder,stem+"_"+DateTime.Now.ToString("yyyyMMdd_HHmmss_fff")+"_"+Guid.NewGuid().ToString("N").Substring(0,6)+".png");
 using(var f=File.Open(path,FileMode.CreateNew))f.Write(bytes,0,bytes.Length);
 try{File.WriteAllText(path+".json",json.Serialize(new {model=model,usage=data.usage}));}catch{}
 return path;
 }
 PictureBox before=new PictureBox(),after=new PictureBox();
 TextBox prompt=new TextBox();
 Button pick=new Button(),send=new Button(),open=new Button();
 ComboBox q=new ComboBox();
 Label status=new Label();
 byte[] input;string stem;bool busy;
 Editor(){
 Text="옷결  /  API 편집기    •    수동 전용";ClientSize=new Size(990,760);MinimumSize=Size;StartPosition=FormStartPosition.CenterScreen;
 Font=new Font("Malgun Gothic",10);BackColor=Color.FromArgb(240,244,246);
 var title=new Label{Text="옷결    /    OPENAI     "+model+"       ·       원본  →  편집 결과",Font=new Font(Font,FontStyle.Bold)};
 Add(title,24,16,900,30);
 Add(before,24,54,460,403);Add(after,504,54,460,403);
 foreach(var p in new[]{before,after}){p.SizeMode=PictureBoxSizeMode.Zoom;p.BackColor=Color.White;}
 prompt.Multiline=true;prompt.ScrollBars=ScrollBars.Vertical;
 prompt.Text="의류 상품 사진을 정밀 보정하세요. 옷걸이와 촬영봉, 확실한 고정핀만 제거하고 가려진 부분은 주변 원단의 결, 광택, 봉제선을 이어 자연스럽게 복원하세요. 실제 단추, 라벨 글자, 한쪽 로고, 비대칭 디테일, 색상, 실루엣, 크롭과 배경은 유지하세요. 소매를 통째로 복제하지 마세요.";
 Add(prompt,24,471,940,100);
 pick.Text="사진 선택";open.Text="결과 폴더";send.Text="유료 편집 1회";
 q.DropDownStyle=ComboBoxStyle.DropDownList;q.Items.AddRange(new string[]{"고품질","중간","저품질"});q.SelectedIndex=0;
 Add(pick,24,588,175,44);Add(q,220,595,135,35);Add(open,375,588,180,44);Add(send,705,588,259,44);
 send.BackColor=Color.FromArgb(15,90,86);send.ForeColor=Color.White;send.Enabled=false;
 status.Text="대기 중   ·   확인 전까지 전송하지 않습니다. 결과 해상도는 원본과 다를 수 있습니다.";
 Add(status,24,653,940,80);
 pick.Click+=Choose;send.Click+=Edit;
 open.Click+=delegate{try{Directory.CreateDirectory(folder);Process.Start(folder);}catch{MessageBox.Show("결과 폴더를 열 수 없습니다.");}};
 FormClosing+=delegate(object s,FormClosingEventArgs e){if(busy){e.Cancel=true;MessageBox.Show("응답 대기 중입니다. 종료해도 과금될 수 있어 완료 후 닫아 주세요.");}};
 }
 void Add(Control c,int x,int y,int w,int h){c.SetBounds(x,y,w,h);Controls.Add(c);}
 void ShowImage(PictureBox p,Image im){var old=p.Image;p.Image=im;if(old!=null)old.Dispose();}
 void Choose(object s,EventArgs e){
 using(var d=new OpenFileDialog{Filter="사진|*.jpg;*.jpeg;*.png"}){
 if(d.ShowDialog()!=DialogResult.OK)return;
 try{using(var im=new Bitmap(d.FileName))using(var ms=new MemoryStream()){
 if(Array.IndexOf(im.PropertyIdList,274)>=0){
 int n=im.GetPropertyItem(274).Value[0];if(n>=2&&n<=8)im.RotateFlip((RotateFlipType)new int[]{0,0,4,2,6,5,1,7,3}[n]);}
 using(var flat=new Bitmap(im.Width,im.Height)){
 using(var g=Graphics.FromImage(flat))g.DrawImageUnscaled(im,0,0);
 flat.Save(ms,System.Drawing.Imaging.ImageFormat.Png);}
 if(ms.Length>=50000000)throw new InvalidDataException();
 input=ms.ToArray();stem=Path.GetFileNameWithoutExtension(d.FileName);
 ShowImage(before,new Bitmap(im));ShowImage(after,null);send.Enabled=true;status.Text=d.SafeFileName+"   "+im.Width+" × "+im.Height;
 }}catch{send.Enabled=false;MessageBox.Show("파일을 읽지 못했거나 PNG 변환 후 50MB 이상입니다.");}
 }}
 async void Edit(object s,EventArgs e){
 if(busy||input==null||String.IsNullOrWhiteSpace(prompt.Text))return;
 string key="";try{key=Key();}catch{}
 if(String.IsNullOrWhiteSpace(key)){MessageBox.Show(@"C:\workspace\.env 또는 환경변수에서 OPENAI_API_KEY를 확인하세요.");return;}
 if(MessageBox.Show(stem+"  /  "+q.Text+"\n사진 한 장과 지시문을 OpenAI에 전송하고 API 비용이 발생합니다. 진행할까요?","유료 편집 확인",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes)return;
 busy=true;pick.Enabled=send.Enabled=q.Enabled=prompt.Enabled=false;
 ShowImage(after,null);status.Text="편집 중   ·   자동 재시도 없음";
 try{
 Directory.CreateDirectory(folder);
 using(var c=new HttpClient(new HttpClientHandler{AllowAutoRedirect=false}){Timeout=TimeSpan.FromMinutes(10)})
 using(var m=Build(input,prompt.Text,new[]{"high","medium","low"}[q.SelectedIndex])){
 c.DefaultRequestHeaders.Authorization=new System.Net.Http.Headers.AuthenticationHeaderValue("Bearer",key);
 using(var r=await c.PostAsync("https://api.openai.com/v1/images/edits",m)){
 if(!r.IsSuccessStatusCode){status.Text="요청 실패 HTTP "+(int)r.StatusCode+"   ·   400 입력 형식 / 401 키 / 403 모델 권한 / 429 한도 확인";return;}
 var body=await r.Content.ReadAsStringAsync();
 var path=await System.Threading.Tasks.Task.Run(()=>Save(body,stem));
 status.Text="저장 완료   "+path;
 using(var im=new Bitmap(path))ShowImage(after,new Bitmap(im));
 }}
 }catch{status.Text="통신 또는 저장 오류입니다. 과금됐을 수 있으니 재시도 전에 결과 폴더와 사용량을 확인하세요.";}
 finally{busy=false;pick.Enabled=send.Enabled=q.Enabled=prompt.Enabled=true;}
 }
 [STAThread]static int Main(string[] args){
 if(args.Length==1&&args[0]=="--test"){
 using(var ui=new Editor()){if(ui.send.Enabled||ui.busy||ui.input!=null)return 3;ui.CreateControl();}folder=Path.Combine(Path.GetTempPath(),Guid.NewGuid().ToString());
 using(var b=new Bitmap(24,24))using(var ms=new MemoryStream()){
 b.Save(ms,System.Drawing.Imaging.ImageFormat.Png);var a=ms.ToArray();
 using(var m=Build(a,"테스트","high")){
 if(m.ReadAsByteArrayAsync().Result.Length<a.Length)return 1;}
 var path=Save(json.Serialize(new {data=new[]{new {b64_json=Convert.ToBase64String(a)}}}),"테스트");
 return File.Exists(path+".json")?0:2;}}
 Application.EnableVisualStyles();Application.Run(new Editor());return 0;
 }
}

