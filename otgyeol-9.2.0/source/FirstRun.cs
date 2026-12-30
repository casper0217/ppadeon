using System;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Windows.Forms;
using System.Drawing;
using System.Threading.Tasks;

internal static class FirstRun {
    const string Url = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx";
    const string Sha = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a";
    static bool Valid(string file) {
        if (!File.Exists(file) || new FileInfo(file).Length != 178648008) return false;
        using (var hash = SHA256.Create())
        using (var input = File.OpenRead(file))
            return BitConverter.ToString(hash.ComputeHash(input)).Replace("-", "").ToLowerInvariant() == Sha;
    }
    internal static bool Ensure(string shared) {
        string target = Path.Combine(shared, "models", "isnet.onnx");
        if (Valid(target)) return true;
        if (File.Exists(target)) {
            MessageBox.Show("isnet.onnx 검증에 실패했습니다. 파일을 다른 폴더로 옮긴 뒤 다시 실행하세요.");
            return false;
        }
        string temp = target + "." + Guid.NewGuid().ToString("N") + ".part";
        ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
        using (var client = new WebClient())
        using (var dialog = new Form()) {
            dialog.Text = "옷결 9.2.1  |  첫 실행";
            dialog.StartPosition = FormStartPosition.CenterScreen;
            dialog.FormBorderStyle = FormBorderStyle.FixedDialog;
            dialog.MaximizeBox = false;
            dialog.ClientSize = new Size(460, 130);
            var label = new Label { Left = 18, Top = 19, Width = 425, Height = 30, Text = "GitHub에서 IS-Net 모델을 준비하고 있습니다 (약 179 MB)." };
            var bar = new ProgressBar { Left = 18, Top = 53, Width = 422, Height = 18 };
            var cancel = new Button { Left = 350, Top = 85, Width = 90, Text = "취소" };
            dialog.Controls.AddRange(new Control[] {label, bar, cancel});
            bool done = false;
            cancel.Click += (s,e) => client.CancelAsync();
            dialog.FormClosing += (s,e) => { if (!done) { e.Cancel = true; client.CancelAsync(); } };
            client.Headers[HttpRequestHeader.UserAgent] = "Otgyeol/9.2.1";
            client.DownloadProgressChanged += (s,e) => bar.Value = (int)Math.Min(100, e.BytesReceived * 100 / 178648008);
            dialog.Shown += async (s,e) => {
                bool ok = false;
                try {
                    await client.DownloadFileTaskAsync(new Uri(Url), temp);
                    label.Text = "모델 파일을 확인하고 있습니다.";
                    if (!Valid(temp)) throw new InvalidDataException("모델 검증 실패");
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

