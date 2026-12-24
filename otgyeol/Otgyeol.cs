using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
internal static class Launcher {
  [STAThread] public static void Main(){
    string root = AppDomain.CurrentDomain.BaseDirectory;
    string python = Path.Combine(root, @"runtime\pythonw.exe");
    string start = Path.Combine(root, @"app\start.py");
    try {
      if (!File.Exists(start) || !File.Exists(python)) throw new FileNotFoundException();
      Process.Start(new ProcessStartInfo(python, "-B \""+start+"\""){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,WindowStyle=ProcessWindowStyle.Hidden});
    } catch(Exception) { MessageBox.Show("\uc555\ucd95\uc744 \ubaa8\ub450 \ud480\uace0 Otgyeol.exe\ub97c \uc2e4\ud589\ud574 \uc8fc\uc138\uc694.","Otgyeol"); }
  }
}
