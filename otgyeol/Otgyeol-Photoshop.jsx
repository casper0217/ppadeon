#target photoshop
(function(){
 var file=File.openDialog("옷결에서 저장한 레이어 PSD를 선택하세요","PSD:*.psd");
 if(!file)return;
 try{
 var src=app.open(file);
 if(src.layers.length<2)throw Error("제품과 배경이 분리된 PSD가 필요합니다.");
 var d=src.duplicate("Otgyeol - "+src.name.replace(/\.psd$/i,""));
 var original=d.layers[0];
 var work=original.duplicate();
 original.visible=false;
 original.name="제품 원본 · 비교용";
 work.name="제품 · 마스크 수정";
 d.activeLayer=work;
 try{executeAction(stringIDToTypeID("layerMaskFromTransparency"),new ActionDescriptor(),DialogModes.NO);}
 catch(e){alert("투명도 변환을 지원하지 않아 제품 복사본을 유지합니다. 레이어 메뉴에서 투명도에서 마스크 만들기를 선택해 주세요.");}
 var touch=d.artLayers.add();
 touch.name="고정핀 · 집게 보정용";
 d.activeLayer=work;
 }catch(e){alert("옷결 Photoshop 연결 오류 — "+e.message);}
})();