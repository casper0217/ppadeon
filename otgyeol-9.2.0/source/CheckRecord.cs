using System;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;
using System.Threading.Tasks;
using System.Linq;
class CheckRecord {
 [STAThread] static void Main(string[] args){
  var page=Path.GetFullPath(args[0]);
  if(!File.ReadAllText(page).Contains("\"id\": \"fixture\""))throw new Exception("Test fixture only");
  var form=new Compare(new[]{page}){Opacity=0,ShowInTaskbar=false};
  var view=form.Controls.OfType<WebView2>().Single();
  var timeout=new Timer{Interval=30000};timeout.Tick+=delegate{Environment.Exit(3);};timeout.Start();
  form.Shown+=async delegate{
   try{
    for(int i=0;i<100 && (view.CoreWebView2==null||!view.Visible||view.Source==null);i++)await Task.Delay(100);
    await Task.Delay(1200);
    var c=view.CoreWebView2;
    Console.WriteLine(await c.ExecuteScriptAsync(@"(()=>{
     const $=s=>document.querySelector(s);
     if(!$('#common').checked)$('#common').click();
     $('#draw').click();
     let p=document.querySelectorAll('.pic')[1],b=p.getBoundingClientRect();
     p.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:b.left+b.width/2,clientY:b.top+b.height/2}));
     $('#note').value='테스트';$('#note').dispatchEvent(new Event('input'));
     $('[data-v=tie]').click(); $('#stats').click();
     return document.querySelectorAll('.user').length>=2 && $('pre').textContent.includes('공통 문제 1');
    })()"));
    await Task.Delay(600);
    Console.WriteLine(await c.ExecuteScriptAsync("document.querySelector('#save').textContent"));
    await c.ExecuteScriptAsync("localStorage.removeItem('maemuse-fixture');localStorage.removeItem('maemuse-fixture-time')");
    c.Reload();await Task.Delay(1400);
    string status=await c.ExecuteScriptAsync("document.querySelector('#save').textContent.includes('복원됨') && document.querySelector('#common').checked && document.querySelector('#note').value==='테스트' && !document.querySelector('#stats').disabled");
    Console.WriteLine("restore="+status);
    Environment.ExitCode=status=="true"?0:1;
   }catch(Exception e){Console.WriteLine(e);Environment.ExitCode=2;}
   form.Close();
  };
  Application.Run(form);
 }
}
