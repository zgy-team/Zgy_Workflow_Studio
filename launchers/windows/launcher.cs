
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Text;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace Zgy.WorkflowStudio.Launcher
{
    internal sealed class RuntimeProbe
    {
        public string Python { get; set; }
        public string Details { get; set; }
    }

    internal static class Program
    {
        private const string Title = "Zgy Workflow Studio";
        private const string Marker = "ZGY_RUNTIME_OK";
        private static readonly JavaScriptSerializer Json = new JavaScriptSerializer();

        [STAThread]
        private static int Main(string[] args)
        {
            bool check = args.Contains("--check");
            bool smoke = args.Contains("--smoke-test");
            bool choose = args.Contains("--choose-python");
            bool noninteractive = check || smoke;
            try { Console.OutputEncoding = Encoding.UTF8; } catch (IOException) { }
            try
            {
                string root = FindRoot(AppDomain.CurrentDomain.BaseDirectory);
                if (root == null && !noninteractive)
                {
                    using (var dialog = new FolderBrowserDialog())
                    {
                        dialog.Description = "请选择完整的 Zgy Workflow Studio 项目目录";
                        if (dialog.ShowDialog() == DialogResult.OK && IsRoot(dialog.SelectedPath))
                            root = Path.GetFullPath(dialog.SelectedPath);
                    }
                }
                if (root == null) return Fail("找不到完整的工作台目录，请将 EXE 保留在项目的 launchers/windows 文件夹内。", noninteractive);
                string explicitPython = Option(args, "--python");
                RuntimeProbe runtime = null;
                if (!String.IsNullOrEmpty(explicitPython))
                    runtime = Probe(root, explicitPython, false);
                else if (!choose)
                {
                    foreach (string candidate in Candidates(root))
                    {
                        runtime = Probe(root, candidate, false);
                        if (runtime != null) break;
                    }
                }
                if (runtime == null && !noninteractive)
                {
                    using (var dialog = new OpenFileDialog())
                    {
                        dialog.Title = "选择已安装 PySide 的 Python 或 Maya mayapy";
                        dialog.Filter = "Python 解释器|python.exe;mayapy.exe|可执行文件|*.exe";
                        dialog.CheckFileExists = true;
                        if (dialog.ShowDialog() == DialogResult.OK)
                            runtime = Probe(root, dialog.FileName, false);
                        else return 0;
                    }
                }
                if (runtime == null) return Fail("未找到可运行的 Python/Qt 环境。请选择装有 PySide2/PySide6 的 Python 3.8+，或 Maya 2024/2025 的 mayapy.exe。", noninteractive);
                if (check || smoke)
                {
                    if (smoke && Probe(root, runtime.Python, true) == null)
                        return Fail("独立工作台隔离启动测试未通过。", true);
                    Write(Json.Serialize(new { root = root, python = runtime.Python, probe = runtime.Details, smoke = smoke }));
                    return 0;
                }
                SaveRuntime(root, runtime.Python);
                string executable = runtime.Python;
                string pythonw = Path.Combine(Path.GetDirectoryName(executable), "pythonw.exe");
                if (String.Equals(Path.GetFileName(executable), "python.exe", StringComparison.OrdinalIgnoreCase) && File.Exists(pythonw))
                    executable = pythonw;
                ProcessStartInfo start = ProcessInfo(executable, root,
                    "-B " + Quote(Path.Combine(root, "launch_workflow_studio.py")) + " --windows-launcher");
                // Hide only the interpreter console. Qt creates its normal GUI window.
                using (Process child = Process.Start(start))
                {
                    if (child == null) return Fail("无法启动工作台。", false);
                    if (child.WaitForExit(1600) && child.ExitCode != 0)
                        return Fail("工作台启动失败。请查看项目 config/workflow_studio/windows-launcher.log。", false);
                }
                return 0;
            }
            catch (Exception ex) { return Fail("启动失败：" + ex.Message, noninteractive); }
        }

        private static string Option(string[] args, string key)
        {
            int i = Array.IndexOf(args, key);
            return i >= 0 && i + 1 < args.Length ? args[i + 1] : null;
        }
        private static bool IsRoot(string root)
        {
            return File.Exists(Path.Combine(root, "launch_workflow_studio.py"))
                && File.Exists(Path.Combine(root, "tools", "probe_windows_runtime.py"))
                && File.Exists(Path.Combine(root, "workflow_studio", "version.py"))
                && File.Exists(Path.Combine(root, "zgy_ui", "__init__.py"));
        }
        private static string FindRoot(string directory)
        {
            DirectoryInfo current = new DirectoryInfo(Path.GetFullPath(directory));
            for (int i = 0; current != null && i <= 3; i++, current = current.Parent)
                if (IsRoot(current.FullName)) return current.FullName;
            return null;
        }
        private static string SettingsPath(string root)
        {
            return Path.Combine(root, "config", "workflow_studio", "windows_launcher.json");
        }
        private static string SavedRuntime(string root)
        {
            try
            {
                string file = SettingsPath(root);
                if (!File.Exists(file) || new FileInfo(file).Length > 8192) return null;
                var value = Json.Deserialize<Dictionary<string, object>>(File.ReadAllText(file, Encoding.UTF8));
                return value != null && value.ContainsKey("python") ? value["python"] as string : null;
            }
            catch (Exception) { return null; }
        }
        private static void SaveRuntime(string root, string python)
        {
            string file = SettingsPath(root);
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                File.WriteAllText(temp, Json.Serialize(new { schema = 1, python = python }), new UTF8Encoding(false));
                if (File.Exists(file)) File.Replace(temp, file, null);
                else File.Move(temp, file);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }

        private static IEnumerable<string> Candidates(string root)
        {
            var result = new List<string>();
            Add(result, SavedRuntime(root));
            Add(result, Path.Combine(root, ".venv", "Scripts", "python.exe"));
            foreach (var hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine })
                foreach (var view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
                    foreach (string python in PythonRegistry(hive, view)) Add(result, python);
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string entry in path.Split(';'))
                if (!String.IsNullOrWhiteSpace(entry)) Add(result, Path.Combine(entry.Trim().Trim('"'), "python.exe"));
            string maya = Environment.GetEnvironmentVariable("MAYA_LOCATION");
            if (!String.IsNullOrWhiteSpace(maya)) Add(result, Path.Combine(maya, "bin", "mayapy.exe"));
            foreach (var hive in new[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine })
                foreach (var view in new[] { RegistryView.Registry64, RegistryView.Registry32 })
                    foreach (string python in MayaRegistry(hive, view)) Add(result, python);
            return result;
        }
        private static void Add(List<string> result, string candidate)
        {
            try
            {
                if (String.IsNullOrWhiteSpace(candidate) || !Path.IsPathRooted(candidate)) return;
                string path = Path.GetFullPath(candidate);
                if (path.StartsWith(@"\\", StringComparison.Ordinal) || path.IndexOf("\\WindowsApps\\", StringComparison.OrdinalIgnoreCase) >= 0) return;
                if (!String.Equals(Path.GetExtension(path), ".exe", StringComparison.OrdinalIgnoreCase) || !File.Exists(path)) return;
                if (!result.Contains(path, StringComparer.OrdinalIgnoreCase)) result.Add(path);
            }
            catch (Exception) { }
        }
        private static IEnumerable<string> PythonRegistry(RegistryHive hive, RegistryView view)
        {
            var result = new List<string>();
            try
            {
                using (var baseKey = RegistryKey.OpenBaseKey(hive, view))
                using (var key = baseKey.OpenSubKey(@"SOFTWARE\Python\PythonCore"))
                {
                    if (key == null) return result;
                    foreach (string version in key.GetSubKeyNames().OrderByDescending(x => x, StringComparer.Ordinal))
                        using (var install = key.OpenSubKey(version + @"\InstallPath"))
                        {
                            if (install == null) continue;
                            string exe = install.GetValue("ExecutablePath") as string;
                            string folder = install.GetValue(null) as string;
                            if (!String.IsNullOrWhiteSpace(exe)) result.Add(exe);
                            else if (!String.IsNullOrWhiteSpace(folder)) result.Add(Path.Combine(folder, "python.exe"));
                        }
                }
            }
            catch (Exception) { }
            return result;
        }
        private static IEnumerable<string> MayaRegistry(RegistryHive hive, RegistryView view)
        {
            var result = new List<string>();
            try
            {
                using (var baseKey = RegistryKey.OpenBaseKey(hive, view))
                using (var key = baseKey.OpenSubKey(@"SOFTWARE\Autodesk\Maya"))
                {
                    if (key == null) return result;
                    foreach (string version in key.GetSubKeyNames().OrderByDescending(x => x, StringComparer.Ordinal))
                        using (var install = key.OpenSubKey(version + @"\Setup\InstallPath"))
                        {
                            if (install == null) continue;
                            string folder = install.GetValue("MAYA_INSTALL_LOCATION") as string;
                            if (!String.IsNullOrWhiteSpace(folder)) result.Add(Path.Combine(folder, "bin", "mayapy.exe"));
                        }
                }
            }
            catch (Exception) { }
            return result;
        }
        private static ProcessStartInfo ProcessInfo(string exe, string root, string arguments)
        {
            var start = new ProcessStartInfo(exe, arguments);
            start.WorkingDirectory = root;start.UseShellExecute = false;start.CreateNoWindow = true;
            start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1";
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            return start;
        }
        private static RuntimeProbe Probe(string root, string candidate, bool smoke)
        {
            var validated = new List<string>();Add(validated, candidate);
            if (validated.Count != 1) return null;
            string python = validated[0];
            var start = ProcessInfo(python, root, "-B " + Quote(Path.Combine(root, "tools", "probe_windows_runtime.py")) + (smoke ? " --smoke" : ""));
            start.RedirectStandardOutput = true;start.RedirectStandardError = true;
            if (smoke) start.EnvironmentVariables["QT_QPA_PLATFORM"] = "offscreen";
            var output = new StringBuilder();var errors = new StringBuilder();
            try
            {
                using (var probe = new Process())
                {
                    probe.StartInfo = start;
                    probe.OutputDataReceived += delegate(object s, DataReceivedEventArgs e) { AppendBounded(output, e.Data); };
                    probe.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e) { AppendBounded(errors, e.Data); };
                    if (!probe.Start()) return null;
                    probe.BeginOutputReadLine();probe.BeginErrorReadLine();
                    if (!probe.WaitForExit(smoke ? 45000 : 12000))
                    {
                        try { probe.Kill(); probe.WaitForExit(2000); } catch (InvalidOperationException) { }
                        return null;
                    }
                    probe.WaitForExit();
                    string details = output.ToString().Split(new[] {'\r','\n'},StringSplitOptions.RemoveEmptyEntries)
                        .LastOrDefault(line => line.StartsWith(Marker + " ",StringComparison.Ordinal));
                    if (probe.ExitCode != 0 || details == null) return null;
                    return new RuntimeProbe { Python=python, Details=details.Substring(Marker.Length+1) };
                }
            }
            catch (Exception) { return null; }
        }
        private static void AppendBounded(StringBuilder buffer, string line)
        {
            if (line == null) return;
            lock (buffer) if (buffer.Length < 8192) buffer.AppendLine(line.Substring(0,Math.Min(line.Length,8192-buffer.Length)));
        }
        // Windows command-line quoting for space, quote and trailing backslash.
        private static string Quote(string text)
        {
            var result = new StringBuilder("\"");int slashes=0;
            foreach(char ch in text)
            {
                if(ch=='\\'){slashes++;continue;}
                if(ch=='"'){result.Append('\\',slashes*2+1);result.Append('"');}
                else {result.Append('\\',slashes);result.Append(ch);}
                slashes=0;
            }
            result.Append('\\',slashes*2);result.Append('"');return result.ToString();
        }
        private static void Write(string text)
        {
            try{Console.WriteLine(text);}catch(IOException){}
        }
        private static int Fail(string message,bool noninteractive)
        {
            if(noninteractive)Write(message);
            else MessageBox.Show(message,Title,MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}
