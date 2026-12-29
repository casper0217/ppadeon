using System;
using System.IO;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Text;
using System.Diagnostics;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

// The original image pixels are never written by the review window.
public class Review : Form
{
    public sealed class Row
    {
        public string id {get;set;}
        public string duplicateOf {get;set;}
        public string mode {get;set;}
        public string output {get;set;}
        public string initial {get;set;}
        public string summary {get;set;}
        public string name {get;set;}
        public int[][] pins {get;set;}
        public string status {get;set;}
        public string @base {get;set;}
        public string edited {get;set;}
        public string original {get;set;}
        public bool? eligible {get;set;}
        public string group {get;set;}
        public override string ToString(){return "["+status+"] "+name;}
    }
    readonly string home;
    readonly JavaScriptSerializer json=new JavaScriptSerializer { MaxJsonLength=64000000 };
    readonly ComboBox rows=new ComboBox(),tools=new ComboBox();
    readonly TextBox group=new TextBox();
    readonly Label statusLine=new Label(),caption=new Label(),reference=new Label();
    readonly CheckBox original=new CheckBox();
    readonly List<object[]> boxes=new List<object[]>();
    readonly string[] codes={"keep","pin","rod","clip","hanger","mannequin","fabric","shoulder","sleeve","symmetry"};
    readonly Color ink=Color.FromArgb(25,54,65),accent=Color.FromArgb(12,100,83);
    readonly TableLayoutPanel body=new TableLayoutPanel();

    readonly View left,right;
    readonly Button approve,reject,edit,undo,importBtn;
    Row current;
    readonly ComboBox mode=new ComboBox(),filter=new ComboBox();
    readonly List<string> ids=new List<string>();
    string[] paths=new string[0];
    int pinIdx;
    bool preview;
    bool busy,loading;
    double zoom=1,cx=.5,cy=.5;
    Button AddButton(FlowLayoutPanel f,string text,EventHandler onClick)
    {
        var b=new Button {Text=text,AutoSize=true,Height=32,Padding=new Padding(6,1,6,1),
          ForeColor=Color.White,BackColor=accent,FlatStyle=FlatStyle.Flat,Margin=new Padding(3)};
        b.FlatAppearance.BorderSize=0;b.Click+=onClick;f.Controls.Add(b);return b;
    }
    FlowLayoutPanel Bar(int index)
    {
        var bar=new FlowLayoutPanel{Dock=DockStyle.Fill,Margin=Padding.Empty,AutoSize=true,WrapContents=true};
        body.Controls.Add(bar,0,index);body.SetColumnSpan(bar,2);return bar;
    }
    static Label TagLine(string title)
    {
        return new Label{Text=title,AutoSize=true,Margin=new Padding(6,9,4,2)};
    }
    public Review(string root)
    {
        home=Path.GetFullPath(root);Text="옷결 9.1.1   |   수정본 검수";
        Font=new Font("Malgun Gothic",10);ForeColor=ink;BackColor=Color.FromArgb(240,244,245);
        StartPosition=FormStartPosition.CenterScreen;MinimumSize=new Size(850,620);
        var work=Screen.PrimaryScreen.WorkingArea;
        Size=new Size(Math.Min(work.Width,1260),Math.Min(work.Height,890));
        body.Dock=DockStyle.Fill;body.Padding=new Padding(12);body.ColumnCount=2;body.RowCount=6;
        body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,50));
        for(int i=0;i<6;i++) body.RowStyles.Add(i==3 ? new RowStyle(SizeType.Percent,100):new RowStyle(SizeType.AutoSize));
        Controls.Add(body);
        var top=Bar(0);rows.DropDownStyle=ComboBoxStyle.DropDownList;rows.Width=365;rows.DropDownWidth=700;
        rows.Margin=new Padding(3,6,3,3);top.Controls.Add(rows);
        rows.SelectedIndexChanged+=delegate{if(!loading)SelectRow();};
        filter.DropDownStyle=ComboBoxStyle.DropDownList;filter.Width=115;
        filter.Items.AddRange(new object[]{"전체","승인 대기","손실","소매","핀","옷걸이","파임","배경","오류","반려","학습 적용"});
        filter.SelectedIndex=0;top.Controls.Add(filter);
        filter.SelectedIndexChanged+=delegate{if(Discard())Reload(current==null?"":current.id);};
        AddButton(top,"일괄 처리",delegate{if(Discard())Bulk();});
        AddButton(top,"변경 확인",delegate{if(Discard())Run("scan","");});
        importBtn=AddButton(top,"수정 PNG 가져오기",delegate{Import();});
        original.Text="오른쪽에 촬영 원본 표시";original.AutoSize=true;original.Margin=new Padding(10,9,3,3);
        original.CheckedChanged+=delegate{if(!loading)ShowRight();};top.Controls.Add(original);
        mode.DropDownStyle=ComboBoxStyle.DropDownList;mode.Width=112;
        mode.Items.AddRange(new object[]{"경계","소매·원단","옷핀","옷걸이","형태"});
        mode.SelectedIndex=0;top.Controls.Add(TagLine("학습 유형"));top.Controls.Add(mode);
        AddButton(top,"모델 적용",delegate{if(current!=null&&Discard())Run("enable","");});
        AddButton(top,"학습 끄기",delegate{if(Discard())Run("off","");});
        AddButton(top,"이전 버전",delegate{if(Discard())Run("rollback","");});
        AddButton(top,"학습 전 비교",delegate{
            if(current==null||String.IsNullOrEmpty(current.output))return;
            var folder=Directory.GetParent(current.output).Parent;
            var path=Path.Combine(folder.Parent.FullName,"편집기록",folder.Name,Path.GetFileNameWithoutExtension(current.original),"학습전.png");
            if(!File.Exists(path)){statusLine.Text="이 컷에 적용된 학습 보정이 없습니다.";return;}
            preview=true;right.LoadPhoto(path);reference.Text="학습 적용 전";RefreshState();
        });
        AddButton(top,"학습 현황",delegate{Run("progress","");});
        AddButton(top,"후보 시험",delegate{if(current!=null&&Discard())Run("trial","");});
        AddButton(top,"시험 종료",delegate{preview=false;ShowRight();});
        AddButton(top,"최초와 비교",delegate{
            if(current==null||!File.Exists(current.initial)){statusLine.Text="별도 최초본이 없습니다.";return;}
            preview=true;right.LoadPhoto(current.initial);reference.Text="최초 편집";RefreshState();
        });
        AddButton(top,"최초 선택",delegate{if(current!=null&&Discard())Run("choose","initial");});
        AddButton(top,"최종 선택",delegate{if(current!=null&&Discard())Run("choose","base");});
        AddButton(top,"수정본 선택",delegate{if(current!=null&&Discard())Run("choose","edited");});
        var second=Bar(1);tools.DropDownStyle=ComboBoxStyle.DropDownList;tools.Width=155;tools.Margin=new Padding(3,6,3,3);
        tools.Items.AddRange(new object[]{"보호 · 로고/단추","고정핀","촬영봉","집게","옷걸이","마네킹","원단 복원","어깨선","소매 끝","측면 대칭"});
        tools.SelectedIndex=0;second.Controls.Add(tools);
        undo=AddButton(second,"한 단계 취소",delegate{if(boxes.Count>0){boxes.RemoveAt(boxes.Count-1);RefreshState();}});
        edit=AddButton(second,"선택 영역 보정",delegate{if(MessageBox.Show(this,"상자 안 원단이 바뀔 수 있습니다. 보호 표시를 확인하세요. 새 PNG를 만들면 이 컷의 기존 승인과 수정본 연결이 해제됩니다. 계속할까요?","부분 보정",MessageBoxButtons.YesNo)==DialogResult.Yes)Run("edit","");});
        AddButton(second,"핀 후보 보기",delegate{
          if(current==null||left.Photo==null||current.pins==null||current.pins.Length==0){statusLine.Text="핀 후보 없음 · 필요하면 직접 표시하세요.";return;}
          int i=pinIdx++%current.pins.Length;int[] b=current.pins[i];
          cx=(b[0]+b[2])*.5/left.Photo.Width;cy=(b[1]+b[3])*.5/left.Photo.Height;
          zoom=8;left.Invalidate();right.Invalidate();
          statusLine.Text="핀 후보 "+(i+1)+" / "+current.pins.Length+" · 화면 중앙을 확인한 뒤 고정핀 도구로 표시하세요.";
        });
        AddButton(second,"화면 맞춤",delegate{ResetZoom();});
        second.Controls.Add(TagLine("왼쪽 드래그로 표시  ·  휠 확대  ·  우클릭 드래그 이동"));
        foreach(var lab in new[]{caption,reference}){lab.AutoSize=true;lab.Margin=new Padding(4,5,3,5);}
        body.Controls.Add(caption,0,2);body.Controls.Add(reference,1,2);
        left=new View(this,true);right=new View(this,false);body.Controls.Add(left,0,3);body.Controls.Add(right,1,3);
        var bottom=Bar(4);bottom.Controls.Add(TagLine("제품 그룹"));group.Width=210;group.Margin=new Padding(3,6,3,3);
        bottom.Controls.Add(group);
        approve=AddButton(bottom,"수정본 승인",delegate{
            if(group.Text.Trim().Length==0){statusLine.Text="동일 제품의 앞뒤 컷에는 같은 그룹을 입력하세요.";group.Focus();return;}
            if(Discard()&&MessageBox.Show(this,current.name+"\n제품 그룹 "+group.Text.Trim()+" · 수정본을 학습 자료로 승인할까요?","승인 확인",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)Run("approve","");
        });
        reject=AddButton(bottom,"반려",delegate{if(Discard()&&MessageBox.Show(this,"이 컷을 반려할까요?","반려 확인",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)Run("reject","");});
        reject.BackColor=Color.FromArgb(143,65,52);
        bottom.Controls.Add(TagLine("같은 제품의 앞뒤 컷은 동일 그룹으로 지정"));
        statusLine.Dock=DockStyle.Fill;statusLine.AutoSize=true;statusLine.Padding=new Padding(3,5,3,5);
        body.Controls.Add(statusLine,0,5);body.SetColumnSpan(statusLine,2);
        FormClosing+=delegate(object sender,FormClosingEventArgs e){if(busy||!Discard())e.Cancel=true;};
        Shown+=delegate{try{Reload("");}catch(Exception ex){statusLine.Text="검수 목록 오류 · "+ex.Message;}};
    }
    bool Discard()
    {
        return boxes.Count==0||MessageBox.Show(this,"아직 보정하지 않은 영역 표시를 지울까요?","영역 표시",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
    }
    void ResetZoom(){zoom=1;cx=cy=.5;left.Invalidate();right.Invalidate();}
    void Reload(string id)
    {
        string path=Path.Combine(home,"..","옷결_공용","learning","list.json");
        try{
            Row[] data=File.Exists(path)?json.Deserialize<Row[]>(File.ReadAllText(path,Encoding.UTF8)):new Row[0];
            loading=true;rows.Items.Clear();int pos=-1;
            if(data!=null)Array.Reverse(data);
            foreach(Row item in data??new Row[0]){
                if(item==null||String.IsNullOrEmpty(item.id))continue;
                if(!String.IsNullOrEmpty(item.duplicateOf) && !File.Exists(item.output))continue;
                if(filter.SelectedIndex>0 && !(item.status+" "+item.summary).Contains(filter.Text))continue;
                if(item.status=="편집 완료")item.status="파일 저장";
                int n=rows.Items.Add(item);if(item.id==id)pos=n;
            }
            rows.SelectedIndex=pos>=0?pos:rows.Items.Count>0?0:-1;
            current=null;loading=false;boxes.Clear();SelectRow();
            if(rows.Items.Count==0)statusLine.Text="검수 목록이 비어 있습니다. 작업 완료 후 변경 확인을 누르세요.";
        }finally{loading=false;}
    }
    void SelectRow()
    {
        if(current!=null&&!Discard()){
            loading=true;rows.SelectedItem=current;loading=false;return;
        }
        pinIdx=0;current=rows.SelectedItem as Row;
        if(current!=null && mode.Items.Contains(current.mode??""))mode.SelectedItem=current.mode;
        boxes.Clear();group.Text=current==null?"":current.group??"";
        loading=true;original.Checked=false;loading=false;
        left.LoadPhoto(current==null?null:current.@base);ResetZoom();ShowRight();
        statusLine.Text=current==null?"검수할 컷이 없습니다.":current.name+"   ·   "+current.status+"  "+current.summary;
    }
    void ShowRight()
    {
        preview=false;
        right.LoadPhoto(current==null?null:original.Checked?current.original:current.edited);
        reference.Text=(original.Checked?"촬영 원본":"수정본")+right.Dimensions;
        RefreshState();
    }
    void RefreshState()
    {
        caption.Text="편집 기준본"+left.Dimensions+"   ·   표시 "+boxes.Count+"개";
        approve.Enabled=!preview&&current!=null&&current.eligible!=false&&left.Photo!=null&&right.Photo!=null&&!original.Checked;
        reject.Enabled=current!=null;importBtn.Enabled=current!=null;undo.Enabled=boxes.Count>0;
        edit.Enabled=boxes.Exists(delegate(object[] b){return (string)b[0]!="keep";});left.Invalidate();
    }
    void Bulk()
    {
        using(var dialog=new Form()){
            dialog.Text="일괄 처리 · "+mode.Text+" · 같은 제품 폴더를 한 그룹으로 사용";
            dialog.Size=new Size(780,510);dialog.StartPosition=FormStartPosition.CenterParent;
            var choices=new CheckedListBox{Dock=DockStyle.Fill,CheckOnClick=true,HorizontalScrollbar=true};
            foreach(Row row in rows.Items)if(row.eligible==true&&!String.IsNullOrEmpty(row.edited))choices.Items.Add(row);
            var bar=new FlowLayoutPanel{Dock=DockStyle.Bottom,Height=46};
            AddButton(bar,"전체 선택",delegate{for(int i=0;i<choices.Items.Count;i++)choices.SetItemChecked(i,true);});
            AddButton(bar,"선택 승인",delegate{dialog.DialogResult=DialogResult.Yes;});
            AddButton(bar,"선택 반려",delegate{dialog.DialogResult=DialogResult.No;});
            dialog.Controls.Add(choices);dialog.Controls.Add(bar);
            var result=dialog.ShowDialog(this);
            if(result!=DialogResult.Yes&&result!=DialogResult.No)return;
            ids.Clear();
            foreach(Row row in choices.CheckedItems)ids.Add(row.id);
            if(ids.Count>0)Run(result==DialogResult.Yes?"bulkApprove":"bulkReject","");
        }
    }
    void Import()
    {
        using(var dialog=new OpenFileDialog{Filter="직접 편집한 PNG|*.png",Multiselect=true,CheckFileExists=true}){
            if(dialog.ShowDialog(this)!=DialogResult.OK||!Discard())return;
            paths=dialog.FileNames;
            Run(paths.Length==1?"import":"importMany",dialog.FileName);
        }
    }
    async void Run(string action,string path)
    {
        if(busy)return;
        busy=true;body.Enabled=false;
        string id=current==null?"":current.id;
        string temp=Path.Combine(Path.GetTempPath(),"otgyeol65_"+Guid.NewGuid().ToString("N")+".json");
        statusLine.Text="처리 중 · "+action;
        try{
            string request=action=="scan"?"{}":json.Serialize(new{id=id,path=path,mode=mode.Text,paths=paths,ids=ids.ToArray(),group=group.Text.Trim(),boxes=boxes.ToArray()});
            File.WriteAllText(temp,request,new UTF8Encoding(false));
            var info=new ProcessStartInfo(Path.Combine(home,"runtime","python.exe"),"-Bu -X utf8 app/track65.py "+(action)+" \""+temp+"\""){
                WorkingDirectory=home,CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            using(var proc=Process.Start(info)){
                Task<string> so=proc.StandardOutput.ReadToEndAsync(),se=proc.StandardError.ReadToEndAsync();
                await Task.Run((Action)proc.WaitForExit);
                string output=(await so).Trim(),error=(await se).Trim();
                string line=output.Length>0?output.Substring(output.LastIndexOf('\n')+1):error.Length>0?error.Substring(error.LastIndexOf('\n')+1):"";
                if(proc.ExitCode==0 && action=="progress"){
                    statusLine.Text="학습 현황 조회 완료";
                    MessageBox.Show(this,output,"학습 현황 · 제품 기준");return;
                }
                if(proc.ExitCode==0 && action=="trial"){
                    preview=true;
                    right.LoadPhoto(Path.Combine(home,"..","옷결_공용","learning","trial",id+".png"));
                    reference.Text="학습 후보 시험본";RefreshState();
                }else if(proc.ExitCode==0 && action!="choose")Reload(id);
                statusLine.Text=(proc.ExitCode==0?"":"작업 실패 · ")+(line.Length==0?"종료 코드 "+proc.ExitCode:line);
            }
        }catch(Exception ex){statusLine.Text="검수 처리 오류 · "+ex.Message;}
        finally{try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){}busy=false;body.Enabled=true;}
    }
    sealed class View:Panel
    {
        readonly Review owner;
        readonly bool isBase;
        public Bitmap Photo;
        bool marking,pan;
        Point start,previous,last;
        string error="";
        public View(Review o,bool b){owner=o;isBase=b;Dock=DockStyle.Fill;DoubleBuffered=true;TabStop=true;BackColor=Color.White;Cursor=Cursors.Cross;}
        public string Dimensions{get{return Photo==null?"":"   "+Photo.Width+" × "+Photo.Height;}}
        protected override void Dispose(bool disposing){if(disposing&&Photo!=null){Photo.Dispose();Photo=null;}base.Dispose(disposing);}
        public void LoadPhoto(string path)
        {
            marking=pan=false;Capture=false;
            if(Photo!=null){Photo.Dispose();Photo=null;}
            error=String.IsNullOrEmpty(path)?"등록된 이미지 없음":"파일을 열 수 없습니다.";
            if(!String.IsNullOrEmpty(path)){
                try{using(var fi=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.ReadWrite|FileShare.Delete))
                    using(var img=Image.FromStream(fi,false,true)){
                        var copy=new Bitmap(img.Width,img.Height,System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
                        using(var g=Graphics.FromImage(copy)){g.CompositingMode=CompositingMode.SourceCopy;g.DrawImageUnscaled(img,0,0);}
                        Photo=copy;
                    }
                }catch(Exception ex){error="이미지 열기 실패 · "+ex.Message;}
            }
            Invalidate();
        }
        RectangleF BoundsForPhoto()
        {
            double s=owner.zoom*Math.Min(Width/(double)Photo.Width,Height/(double)Photo.Height);
            double w=s*Photo.Width,h=s*Photo.Height;
            return new RectangleF((float)(Width*.5-owner.cx*w),(float)(Height*.5-owner.cy*h),(float)w,(float)h);
        }
        Point Pixel(Point p)
        {
            var b=BoundsForPhoto();
            return new Point(Math.Max(0,Math.Min(Photo.Width,(int)Math.Round((p.X-b.X)*Photo.Width/b.Width))),
                Math.Max(0,Math.Min(Photo.Height,(int)Math.Round((p.Y-b.Y)*Photo.Height/b.Height))));
        }
        void Box(Graphics g,Point p,Point q,string k)
        {
            var b=BoundsForPhoto();
            float sx=b.Width/Photo.Width,sy=b.Height/Photo.Height;
            float x=b.X+Math.Min(p.X,q.X)*sx,y=b.Y+Math.Min(p.Y,q.Y)*sy;
            using(var pen=new Pen(k=="keep"?Color.LimeGreen:Color.OrangeRed,2)){
                g.DrawRectangle(pen,x,y,Math.Abs(q.X-p.X)*sx,Math.Abs(q.Y-p.Y)*sy);
                int idx=Array.IndexOf(owner.codes,k);if(idx>=0)TextRenderer.DrawText(g,owner.tools.Items[idx].ToString(),Font,new Point((int)x,(int)y),Color.White,owner.ink);
            }
        }
        protected override void OnPaint(PaintEventArgs e)
        {
            if(Photo==null){TextRenderer.DrawText(e.Graphics,error,Font,ClientRectangle,owner.ink,TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter);return;}
            using(var check=new HatchBrush(HatchStyle.LargeCheckerBoard,Color.FromArgb(232,237,240),Color.FromArgb(250,251,252)))e.Graphics.FillRectangle(check,ClientRectangle);
            e.Graphics.DrawImage(Photo,BoundsForPhoto());
            if(!isBase)return;
            foreach(var b in owner.boxes)Box(e.Graphics,new Point((int)b[1],(int)b[2]),new Point((int)b[3],(int)b[4]),(string)b[0]);
            if(marking)Box(e.Graphics,start,last,owner.codes[owner.tools.SelectedIndex]);
        }
        protected override void OnResize(EventArgs e){base.OnResize(e);Invalidate();}
        void MoveCenter(double x,double y){owner.cx=Math.Max(0,Math.Min(1,x));owner.cy=Math.Max(0,Math.Min(1,y));owner.left.Invalidate();owner.right.Invalidate();}
        protected override void OnMouseWheel(MouseEventArgs e)
        {
            if(Photo==null||pan||marking)return;
            var old=BoundsForPhoto();owner.zoom=Math.Max(1,Math.Min(24,owner.zoom*(e.Delta>0?1.4:1/1.4)));
            if(owner.zoom<=1.001){owner.ResetZoom();return;}
            var b=BoundsForPhoto();
            MoveCenter(owner.cx+(e.X-Width*.5)*(1/old.Width-1/b.Width),owner.cy+(e.Y-Height*.5)*(1/old.Height-1/b.Height));
        }
        protected override void OnMouseDown(MouseEventArgs e)
        {
            Focus();if(Photo==null)return;
            if(e.Button==MouseButtons.Right){pan=true;previous=e.Location;Capture=true;}
            else if(isBase&&e.Button==MouseButtons.Left&&BoundsForPhoto().Contains(e.Location)){marking=true;Capture=true;start=last=Pixel(e.Location);}
        }
        protected override void OnMouseMove(MouseEventArgs e)
        {
            if(Photo==null)return;
            if(pan){var b=BoundsForPhoto();MoveCenter(owner.cx+(previous.X-e.X)/b.Width,owner.cy+(previous.Y-e.Y)/b.Height);previous=e.Location;}
            if(marking){last=Pixel(e.Location);Invalidate();}
        }
        protected override void OnMouseUp(MouseEventArgs e)
        {
            if(marking&&e.Button==MouseButtons.Left){
                last=Pixel(e.Location);
                if(start.X!=last.X&&start.Y!=last.Y)
                    owner.boxes.Add(new object[]{owner.codes[owner.tools.SelectedIndex],Math.Min(start.X,last.X),Math.Min(start.Y,last.Y),Math.Max(start.X,last.X),Math.Max(start.Y,last.Y)});
                owner.RefreshState();
            }
            marking=pan=false;Capture=false;Invalidate();
        }
    }
}
