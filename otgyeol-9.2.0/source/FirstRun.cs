using System;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Drawing;
using System.Threading.Tasks;

internal static class FirstRun {
    static readonly string[][] Entries = {
        new string[] {"isnet.onnx","178648008","60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a","https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"},
        new string[] {"fashion_int8.onnx","93973410","dae6e934667af50590c3d0ca69c7b14edc71f4df1b4f670e5ba6bc623495b691","https://huggingface.co/Marqo/marqo-fashionSigLIP/resolve/c56244cc94f92419e8369fa71efdaf403b124ce8/onnx/vision_model_int8.onnx"},
        new string[] {"siglip2_int8.onnx","94553333","0dd31785a2713f1113ef2272472165c69d580473dae38d7b47568ac587795e70","https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/resolve/dedd1e35000301332db9d8d769b3c0f9d5af72ad/onnx/vision_model_int8.onnx"},
        new string[] {"fashion_fp16.onnx","185947013","a6d3e644416e543c62344c06f7dc8be5687633901a2931faccbe28688e30737e","https://huggingface.co/Marqo/marqo-fashionSigLIP/resolve/c56244cc94f92419e8369fa71efdaf403b124ce8/onnx/vision_model_fp16.onnx"},
        new string[] {"siglip2_fp16.onnx","186039516","a1959f7bd3993a607e48839f6d01e25b876fe76afda301b028b78eef68aabd95","https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX/resolve/dedd1e35000301332db9d8d769b3c0f9d5af72ad/onnx/vision_model_fp16.onnx"},
        new string[] {"sam2_hiera_tiny.encoder.onnx","134261315","4cc015ee18520e93f8c7ddfeaca7436039daaaaf19721b4b96a8810a805e82f7","https://huggingface.co/vietanhdev/segment-anything-2-onnx-models/resolve/071f58077599431edd0e5d2ac52ecca4c78f1cab/sam2_hiera_tiny.encoder.onnx"},
        new string[] {"sam2_hiera_tiny.decoder.onnx","20640886","f5a4bd656c143899fb7f52d64ed81e6f6aeb37d477a0b6da50146ac7cf2187bf","https://huggingface.co/vietanhdev/segment-anything-2-onnx-models/resolve/071f58077599431edd0e5d2ac52ecca4c78f1cab/sam2_hiera_tiny.decoder.onnx"},
        new string[] {"lama_fp32.onnx","208044816","1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6","https://huggingface.co/Carve/LaMa-ONNX/resolve/c3c0c9e468934d62e79c329e35d82dd09ff8c444/lama_fp32.onnx"},
        new string[] {"model.onnx","972666916","58f621f00f5d756097615970a88a791584600dcf7c45b18a0a6267535a1ebd3c","https://huggingface.co/onnx-community/BiRefNet-ONNX/resolve/534d3c82d3bb8b2f0867db6dfbc3a525b8e42f67/onnx/model.onnx"},
    };
    static bool Valid(string file, string expected) {
        using (var hash = SHA256.Create())
        using (var input = File.OpenRead(file))
            return BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant() == expected;
    }
    internal static bool Ensure(string shared) {
        for(int i=0;i<Entries.Length;i++) {
            var entry=Entries[i];
            string target = Path.Combine(shared, "models", entry[0]);
            if (File.Exists(target) && new FileInfo(target).Length==long.Parse(entry[1])) continue;
            if(File.Exists(target)) {
                MessageBox.Show("파일 크기가 다릅니다. 다른 폴더로 옮긴 후 다시 실행하세요.\n"+target);
                return false;
            }
            if(!Get(target,entry,i+1)) return false;
        }
        return true;
    }
    static bool Get(string target,string[] entry,int index) {
        string temp = target + "." + Guid.NewGuid().ToString("N") + ".part";
        ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
        using (var client = new WebClient())
        using (var dialog = new Form()) {
            dialog.Text = "옷결 9.3.0  |  첫 실행";
            dialog.StartPosition = FormStartPosition.CenterScreen;
            dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.MaximizeBox = false;
            dialog.ClientSize = new Size(460, 130);
            var label = new Label { Left = 18, Top = 19, Width = 425, Height = 30, Text = "모델 다운로드 " + index + "/9   " + entry[0] + "   " + (long.Parse(entry[1])/1000000) + " MB" };
            var bar = new ProgressBar { Left = 18, Top = 53, Width = 422, Height = 18 };
            var cancel = new Button { Left = 350, Top = 85, Width = 90, Text = "취소" };
            dialog.Controls.AddRange(new Control[] {label, bar, cancel});
            bool done = false;
            cancel.Click += (s,e) => client.CancelAsync();
            dialog.FormClosing += (s,e) => { if (!done) { e.Cancel = true; client.CancelAsync(); } };
            client.Headers[HttpRequestHeader.UserAgent] = "Otgyeol/9.3.0";
            client.DownloadProgressChanged += (s,e) => bar.Value = (int)Math.Min(100, e.BytesReceived * 100 / long.Parse(entry[1]));
            dialog.Shown += async (s,e) => {
                bool ok = false;
                try {
                    await client.DownloadFileTaskAsync(new Uri(entry[3]), temp);
                    label.Text = "모델 파일을 확인하고 있습니다.";
                    if (!Valid(temp,entry[2])) throw new InvalidDataException("모델 검증 실패");
                    File.Move(temp, target);
                    ok = true;
                } catch (OperationCanceledException) {
                } catch (Exception ex) {
                    MessageBox.Show("모델 준비 실패. 인터넷 연결과 쓰기 권한을 확인한 뒤 다시 실행하세요.\n" + ex.Message);
                } finally {
                    try { File.Delete(temp); } catch (IOException) {} catch (UnauthorizedAccessException) {}
                    done = true;
                    dialog.DialogResult = ok ? DialogResult.OK : DialogResult.Cancel;
                }
            };
            return dialog.ShowDialog() == DialogResult.OK;
        }
    }
}

