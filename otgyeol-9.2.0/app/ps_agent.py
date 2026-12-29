from pathlib import Path
import json
import subprocess


def prepare(source, cut):
    target = cut.with_name(cut.stem + '_Photoshop.psd')
    if target.exists():
        raise FileExistsError(target)
    script = r"""
(function(original, cut, output){
    var old = app.displayDialogs, active = app.documents.length ? app.activeDocument : null;
    var doc, ref, opened=[];
    function load(path){
        var file=new File(path);
        for(var i=0;i<app.documents.length;i++){
            try{if(app.documents[i].fullName.fsName.toLowerCase()==file.fsName.toLowerCase())
                throw new Error("Already open: "+file.name);}
            catch(e){if(e.message.indexOf("Already open")>=0)throw e;}
        }
        var d=app.open(file);
        opened.push(d);
        return d;
    }
    try{
        app.displayDialogs=DialogModes.NO;
        doc=load(cut);
        var product=doc.activeLayer;
        product.name="제품";
        executeAction(stringIDToTypeID("layerMaskFromTransparency"),new ActionDescriptor(),DialogModes.NO);
        ref=load(original);
        if(ref.width.as("px")!=doc.width.as("px") || ref.height.as("px")!=doc.height.as("px"))
            throw Error("Original size mismatch");
        ref.activeLayer.duplicate(doc,ElementPlacement.PLACEATBEGINNING);
        app.activeDocument=doc;
        var base=doc.layers[0];
        base.name="촬영 원본";
        base.visible=false;
        base.move(product,ElementPlacement.PLACEAFTER);
        doc.activeLayer=product;
        doc.artLayers.add().name="핀 및 집게 보정";
        var opts=new PhotoshopSaveOptions();
        opts.layers=true;
        doc.saveAs(new File(output),opts,true,Extension.LOWERCASE);
        return "OK";
    }finally{
        for(var j=opened.length-1;j>=0;j--)opened[j].close(SaveOptions.DONOTSAVECHANGES);
        app.displayDialogs=old;
        if(active)app.activeDocument=active;
    }
})(ARGS)
""".replace('ARGS', ','.join(json.dumps(p.resolve().as_posix()) for p in (source,cut,target)))
    command = """$ErrorActionPreference='Stop'
$ps=New-Object -ComObject Photoshop.Application
$ps.DoJavaScript([Console]::In.ReadToEnd())"""
    result = subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],
                            input=script.encode('ascii','backslashreplace'), capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW,timeout=180)
    if result.returncode or not target.is_file() or not target.stat().st_size:
        raise RuntimeError('Photoshop 연결 또는 마스크 생성 실패 · 설치 및 열린 문서 확인 '+result.stderr.decode('mbcs','replace')[:120])
    return target
