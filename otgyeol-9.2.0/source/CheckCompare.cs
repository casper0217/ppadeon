using System;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;
class CheckCompare:Form {
 [STAThread] static void Main(string[] args){Application.Run(new CheckCompare(Path.GetFullPath(args[0])));}
 CheckCompare(string page){
  Width=1400;Height=850;Opacity=0;ShowInTaskbar=false;
  var w=new WebView2{Dock=DockStyle.Fill};Controls.Add(w);
  var timeout=new Timer{Interval=45000};
  timeout.Tick+=delegate {Environment.Exit(3);};timeout.Start();
  Shown+=async delegate{
   var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Path.GetTempPath(),"OtgyeolCompareTest"));
   await w.EnsureCoreWebView2Async(env);
   var c=w.CoreWebView2;
   c.NavigationCompleted+=async(s,e)=>{
    var res=await c.ExecuteScriptAsync(@"(()=>{
      const $=q=>document.querySelector(q),click=q=>$(q).click();
      try{
       const data=JSON.parse($('#data').textContent);
       if(!data.pairs.every(x=>x.valid)||!$('#stats').disabled)throw Error('pairing');
       if([...document.images].some(im=>!im.naturalWidth))throw Error('image');
       click('#plus'); if($('#zoom').textContent==='100%')throw Error('zoom');
       click('#draw');document.querySelectorAll('img')[1].dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,clientX:700,clientY:400}));
       if(!$('.user'))throw Error('mark');click('#undo');click('#draw');click('#marks');
       for(let p of data.pairs){click('[data-v=A]');click('#next')}
       click('#stats');if(!$('dialog').open||!$('pre').textContent.includes('최대형'))throw Error('stats');
       if(!localStorage.getItem('maemuse-'+data.id))throw Error('storage');
       localStorage.removeItem('maemuse-'+data.id);
       return 'PASS'
      }catch(e){return String(e)}
    })()");
    Console.WriteLine(res);
    Environment.ExitCode=res=="\"PASS\""?0:1;
    Close();
   };w.Source=new Uri(page);
  };
 }
}
