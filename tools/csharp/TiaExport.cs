// TiaExport.cs —— TIA Openness 只读导出器（与 tools/export_all.ps1 同构，用于 A/B 对比）
//
// 编译（Windows 自带 csc.exe，不需要 .NET SDK / NuGet）：
//   powershell -NoProfile -ExecutionPolicy Bypass -File tools\csharp\build.ps1 `
//       -Dll "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"
//
// 只读约束（与 PS 版一致）：绝不 Save / Download / Delete；--compile 只做内存态编译，结束 Dispose。
// 版本兼容：只使用 V16/V17/V19 共有的 API（已用反射逐成员核对）。
// 语言级别：C# 5（in-box csc 4.0.30319 支持），不使用任何 NuGet 包。
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;
using Siemens.Engineering;
using Siemens.Engineering.Cax;
using Siemens.Engineering.Compiler;
using Siemens.Engineering.HW;
using Siemens.Engineering.HW.Features;
using Siemens.Engineering.SW;
using Siemens.Engineering.SW.Blocks;
using Siemens.Engineering.SW.Tags;
using Siemens.Engineering.SW.Types;

namespace TiaExport
{
    internal sealed class Row
    {
        public string Kind;
        public string Plc;
        public string Group;
        public string Name;
        public string Language;
        public string File;
        public long Bytes;
        public string Error;
    }

    internal sealed class CompileState
    {
        public string Object;
        public string State;
        public int Messages;
        public int Seconds;
    }

    internal sealed class CompileMessage
    {
        public string Object;
        public string Severity;
        public string Path;
        public string Message;
    }

    internal sealed class Options
    {
        public string Dll = "";
        public string Out = "";
        public string Project = "";
        public string ProjectNameLike = "";
        public string Plc = "";
        public bool Compile;
        public bool NoBlocks;
        public bool WithAml;
        public bool WithDbSnapshot;
        public bool Help;
        public bool SelfTest;

        public static Options Parse(string[] args)
        {
            Options o = new Options();
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i];
                if (a == "--dll") { o.Dll = Next(args, ref i, a); }
                else if (a == "--out") { o.Out = Next(args, ref i, a); }
                else if (a == "--project") { o.Project = Next(args, ref i, a); }
                else if (a == "--project-name-like") { o.ProjectNameLike = Next(args, ref i, a); }
                else if (a == "--plc") { o.Plc = Next(args, ref i, a); }
                else if (a == "--compile") { o.Compile = true; }
                else if (a == "--no-blocks") { o.NoBlocks = true; }
                else if (a == "--aml") { o.WithAml = true; }
                else if (a == "--snapshot") { o.WithDbSnapshot = true; }
                else if (a == "--help" || a == "-h" || a == "/?") { o.Help = true; }
                else if (a == "--self-test") { o.SelfTest = true; }
                else { throw new ArgumentException("未知参数: " + a); }
            }
            if (!o.Help && !o.SelfTest)
            {
                if (o.Dll.Length == 0) { throw new ArgumentException("缺少 --dll <Siemens.Engineering.dll>"); }
                if (o.Out.Length == 0) { throw new ArgumentException("缺少 --out <导出目录>"); }
            }
            return o;
        }

        private static string Next(string[] args, ref int i, string name)
        {
            if (i + 1 >= args.Length) { throw new ArgumentException(name + " 缺少取值"); }
            i++;
            return args[i];
        }
    }

    internal static class Program
    {
        private const string ProgramVersion = "0.1.0";

        // Openness 要求调用线程为 STA（官方示例同样是 [STAThread]）；MTA 下 TiaPortal 构造会挂起
        [STAThread]
        private static int Main(string[] args)
        {
            Options o;
            try
            {
                o = Options.Parse(args);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine("参数错误: " + ex.Message);
                PrintHelp();
                return 2;
            }
            if (o.Help) { PrintHelp(); return 0; }
            if (o.SelfTest) { return SelfTest.Run(); }

            Exporter exporter = new Exporter(o);
            return exporter.Run();
        }

        private static void PrintHelp()
        {
            Console.WriteLine("TiaExport " + ProgramVersion + " —— TIA Openness 只读导出（export_all.ps1 的 C# 对等实现）");
            Console.WriteLine();
            Console.WriteLine("用法: TiaExport --dll <Siemens.Engineering.dll> --out <目录> [选项]");
            Console.WriteLine();
            Console.WriteLine("  --dll <path>                Openness 程序集（必须与编译时引用的版本一致）");
            Console.WriteLine("  --out <dir>                 导出根目录");
            Console.WriteLine("  --project <ap1x>            无界面打开工程文件（推荐）；省略则附着已打开的实例");
            Console.WriteLine("  --project-name-like <pat>   附着模式下按名称筛选工程（支持 * ? 通配）");
            Console.WriteLine("  --plc <pat>                 只导出名称匹配的 PLC（支持 * ? 通配）");
            Console.WriteLine("  --compile                   内存态编译（仅自建实例；不保存），明细写 compile-report.json");
            Console.WriteLine("  --no-blocks                 跳过块/UDT/变量表导出（只做编译）");
            Console.WriteLine("  --snapshot                  额外导出 DB 接口快照（按 DataBlock 基类判定）");
            Console.WriteLine("  --aml                       额外导出 AML（设备级，跳过 HMI/驱动/交换机）");
            Console.WriteLine("  --self-test                 运行不依赖 Openness 的自检");
            Console.WriteLine("  --help                      显示本帮助");
        }
    }

    internal sealed class Exporter
    {
        private readonly Options _o;
        private readonly List<string> _log = new List<string>();
        private readonly List<Row> _rows = new List<Row>();
        private readonly List<CompileState> _compileStates = new List<CompileState>();
        private readonly List<CompileMessage> _compileMessages = new List<CompileMessage>();

        private string _mode = "";
        private string _tiaVersion = "";
        private string _projectName = "";
        private string _projectPath = "";
        private readonly List<string> _plcs = new List<string>();
        private string _amlState = "off";
        private readonly Stopwatch _total = Stopwatch.StartNew();

        public Exporter(Options o) { _o = o; }

        public int Run()
        {
            Directory.CreateDirectory(_o.Out);

            Assembly asm;
            try
            {
                string dllDir = Path.GetDirectoryName(Path.GetFullPath(_o.Dll));
                AppDomain.CurrentDomain.AssemblyResolve += delegate(object s, ResolveEventArgs e)
                {
                    return ResolveSibling(dllDir, e.Name);
                };
                // 必须先加载程序集，再接触任何 Siemens 类型；
                // RunOpenness 标了 NoInlining，避免 JIT 编译本方法时提前解析 Siemens.Engineering。
                asm = Assembly.LoadFrom(_o.Dll);
                _tiaVersion = asm.GetName().Version.ToString();
                L("Openness: " + _tiaVersion + "  " + _o.Dll);
                WarnOnVersionMismatch(asm);
            }
            catch (Exception ex)
            {
                L("LOAD_FAIL: " + Unwrap(ex));
                WriteExportLog();
                return 2;
            }

            return RunOpenness();
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private int RunOpenness()
        {
            TiaPortal tia = null;
            Project proj = null;
            bool ownTia = false;
            try
            {
                if (_o.Project.Length > 0)
                {
                    if (!System.IO.File.Exists(_o.Project)) { throw new Exception("工程文件不存在: " + _o.Project); }
                    Stopwatch sw = Stopwatch.StartNew();
                    tia = new TiaPortal(TiaPortalMode.WithoutUserInterface);
                    ownTia = true;
                    L("Mode: headless open（自建实例，只读，结束 Dispose）");
                    proj = tia.Projects.Open(new FileInfo(_o.Project));
                    _mode = "headless";
                    L(FormatSeconds("Opened in {0:N1}s", sw.Elapsed.TotalSeconds));
                }
                else
                {
                    IList<TiaPortalProcess> procs = TiaPortal.GetProcesses();
                    L("TIA processes: " + procs.Count);
                    if (procs.Count < 1)
                    {
                        throw new Exception("NO_INSTANCE：没有可附着的 TIA 实例（改用 --project <工程文件> 可直接打开）");
                    }
                    tia = procs[0].Attach();
                    _mode = "attach";
                    L("Mode: attach (read-only, no save, no close)");
                    L("Open projects: " + tia.Projects.Count);

                    if (_o.ProjectNameLike.Length > 0)
                    {
                        foreach (Project p in tia.Projects)
                        {
                            if (WildcardMatch(_o.ProjectNameLike, p.Name)) { proj = p; break; }
                        }
                    }
                    if (proj == null && tia.Projects.Count >= 1) { proj = tia.Projects[0]; }
                }
                if (proj == null) { throw new Exception("No open project found."); }

                _projectName = proj.Name;
                _projectPath = proj.Path.FullName;
                L("Project: " + _projectName);
                L("Path   : " + _projectPath);

                foreach (Device dev in proj.Devices)
                {
                    List<Software> softwares = new List<Software>();
                    HashSet<string> seen = new HashSet<string>();
                    foreach (DeviceItem item in dev.DeviceItems)
                    {
                        CollectSoftware(item, softwares, seen);
                    }
                    foreach (Software sw in softwares)
                    {
                        PlcSoftware plc = sw as PlcSoftware;
                        if (plc == null) { continue; }
                        if (_o.Plc.Length > 0 && !WildcardMatch(_o.Plc, plc.Name))
                        {
                            L("skip PLC: " + plc.Name);
                            continue;
                        }
                        _plcs.Add(plc.Name);

                        if (_o.Compile)
                        {
                            if (ownTia) { CompilePlc(plc); }
                            else { L("WARN: --compile 只在 --project 自建实例下生效，已忽略（附着模式不改工程）"); }
                        }
                        if (_o.NoBlocks) { continue; }

                        string plcRoot = Path.Combine(_o.Out, SafeName(plc.Name));
                        Directory.CreateDirectory(plcRoot);
                        L("PLC: " + plc.Name);
                        ParseBlocks(plc.BlockGroup, "", plcRoot, plc.Name);
                        ParseTypes(plc.TypeGroup, "", plcRoot, plc.Name);
                        ParseTagTables(plc.TagTableGroup, "", plcRoot, plc.Name);
                    }
                }

                if (_o.WithAml)
                {
                    string amlDir = Path.Combine(_o.Out, "AML");
                    Directory.CreateDirectory(amlDir);
                    L("AML: 开始（设备级，跳过 HMI/驱动/交换机）");
                    ExportAmlPerDevice(proj, amlDir);
                    _amlState = "attempted";
                }
            }
            catch (Exception ex)
            {
                L("FATAL: " + Unwrap(ex));
                if (ex.InnerException != null) { L("  inner: " + ex.InnerException.Message); }
            }
            finally
            {
                if (tia != null)
                {
                    try { tia.Dispose(); } catch { }
                }
            }

            WriteIndexCsv();
            WriteManifest();

            int ok = _rows.Count(r => r.Error.Length == 0);
            int bad = _rows.Count - ok;
            L("Exported OK = " + ok + "   Failed = " + bad);
            foreach (Row r in _rows.Where(r => r.Error.Length > 0).OrderBy(r => r.Kind).ThenBy(r => r.Name))
            {
                L("  FAIL " + r.Kind + " " + r.Name + " : " + r.Error);
            }
            L("DONE");
            WriteExportLog();
            return 0;
        }

        // ---------------- 导出 ----------------

        private void ParseBlocks(PlcBlockGroup group, string relPath, string plcRoot, string plcName)
        {
            string dir = Path.Combine(plcRoot, Path.Combine("Program blocks", relPath));
            Directory.CreateDirectory(dir);
            foreach (PlcBlock b in group.Blocks)
            {
                string file = Path.Combine(dir, SafeName(b.Name) + ".xml");
                string lang = "";
                try { lang = b.ProgrammingLanguage.ToString(); } catch { }
                try
                {
                    b.Export(new FileInfo(file), ExportOptions.None);
                    AddRow("Block", plcName, relPath, b.Name, lang, file, new FileInfo(file).Length, "");
                    if (_o.WithDbSnapshot && (b is DataBlock))
                    {
                        InterfaceSnapshot snap = null;
                        try { snap = b.GetService<InterfaceSnapshot>(); } catch { }
                        if (snap != null)
                        {
                            string sdir = Path.Combine(plcRoot, Path.Combine("DB snapshot", relPath));
                            Directory.CreateDirectory(sdir);
                            string sfile = Path.Combine(sdir, SafeName(b.Name) + ".snapshot.xml");
                            try
                            {
                                snap.Export(new FileInfo(sfile), ExportOptions.WithReadOnly);
                                AddRow("DbSnapshot", plcName, relPath, b.Name, lang, sfile, new FileInfo(sfile).Length, "");
                            }
                            catch (Exception ex)
                            {
                                AddRow("DbSnapshot", plcName, relPath, b.Name, lang, "", 0, Unwrap(ex));
                            }
                        }
                    }
                }
                catch (Exception ex)
                {
                    AddRow("Block", plcName, relPath, b.Name, lang, "", 0, Unwrap(ex));
                }
            }
            foreach (PlcBlockGroup g in group.Groups)
            {
                string sub = relPath.Length > 0 ? Path.Combine(relPath, SafeName(g.Name)) : SafeName(g.Name);
                ParseBlocks(g, sub, plcRoot, plcName);
            }
        }

        private void ParseTypes(PlcTypeGroup group, string relPath, string plcRoot, string plcName)
        {
            string dir = Path.Combine(plcRoot, Path.Combine("PLC data types", relPath));
            Directory.CreateDirectory(dir);
            foreach (PlcType t in group.Types)
            {
                string file = Path.Combine(dir, SafeName(t.Name) + ".xml");
                try
                {
                    t.Export(new FileInfo(file), ExportOptions.None);
                    AddRow("Type", plcName, relPath, t.Name, "", file, new FileInfo(file).Length, "");
                }
                catch (Exception ex)
                {
                    AddRow("Type", plcName, relPath, t.Name, "", "", 0, Unwrap(ex));
                }
            }
            foreach (PlcTypeGroup g in group.Groups)
            {
                string sub = relPath.Length > 0 ? Path.Combine(relPath, SafeName(g.Name)) : SafeName(g.Name);
                ParseTypes(g, sub, plcRoot, plcName);
            }
        }

        private void ParseTagTables(PlcTagTableGroup group, string relPath, string plcRoot, string plcName)
        {
            string dir = Path.Combine(plcRoot, Path.Combine("PLC tags", relPath));
            Directory.CreateDirectory(dir);
            foreach (PlcTagTable tt in group.TagTables)
            {
                string file = Path.Combine(dir, SafeName(tt.Name) + ".xml");
                try
                {
                    tt.Export(new FileInfo(file), ExportOptions.None);
                    AddRow("TagTable", plcName, relPath, tt.Name, "", file, new FileInfo(file).Length, "");
                }
                catch (Exception ex)
                {
                    AddRow("TagTable", plcName, relPath, tt.Name, "", "", 0, Unwrap(ex));
                }
            }
            foreach (PlcTagTableGroup g in group.Groups)
            {
                string sub = relPath.Length > 0 ? Path.Combine(relPath, SafeName(g.Name)) : SafeName(g.Name);
                ParseTagTables(g, sub, plcRoot, plcName);
            }
        }

        private void ExportAmlPerDevice(Project proj, string outDir)
        {
            CaxProvider cax = null;
            try { cax = proj.GetService<CaxProvider>(); } catch { }
            if (cax == null) { L("AML: SKIP（无 CaxProvider）"); return; }

            int done = 0;
            int skip = 0;
            foreach (Device dev in proj.Devices)
            {
                string name = "";
                string tid = "";
                try { name = dev.Name; } catch { }
                try { tid = dev.TypeIdentifier; } catch { }
                if (Regex.IsMatch(tid ?? "", "Hmi|Scalance|Drive|S120|G120", RegexOptions.IgnoreCase))
                {
                    skip++;
                    AddRow("Aml", "", "", name, "", "", 0, "SKIP unsupported type: " + tid);
                    continue;
                }
                string file = Path.Combine(outDir, SafeName(name) + ".aml");
                try
                {
                    cax.Export(dev, new FileInfo(file), new FileInfo(Path.Combine(outDir, SafeName(name) + ".log")));
                    if (System.IO.File.Exists(file))
                    {
                        done++;
                        AddRow("Aml", "", "", name, "", file, new FileInfo(file).Length, "");
                    }
                    else
                    {
                        AddRow("Aml", "", "", name, "", "", 0, "export returned but file missing");
                    }
                }
                catch (Exception ex)
                {
                    AddRow("Aml", "", "", name, "", "", 0, Unwrap(ex));
                }
            }
            L("AML: 成功 " + done + " 个设备，跳过 " + skip + " 个不支持类型");
        }

        // ---------------- 编译 ----------------

        private void CompilePlc(PlcSoftware sw)
        {
            L("COMPILE: 开始（内存态，不保存）" + sw.Name);
            L("COMPILE: 直接按块组编译（跳过安全组，避免整体编译被 F 权限拒绝）");
            int n = 0;
            foreach (PlcBlockGroup g in sw.BlockGroup.Groups)
            {
                string gn = "";
                try { gn = g.Name; } catch { }
                if (Regex.IsMatch(gn ?? "", "Safe", RegexOptions.IgnoreCase))
                {
                    L("  SKIP 安全组: " + gn);
                    AddCompileState("SKIP:" + gn, "SKIPPED", 0, 0);
                    continue;
                }
                CompileOne(g, gn);
                n++;
            }
            L("COMPILE: 已尝试 " + n + " 个块组");
        }

        private void CompileOne(PlcBlockGroup group, string label)
        {
            ICompilable cp = null;
            try { cp = group.GetService<ICompilable>(); } catch { }
            if (cp == null) { L("  COMPILE " + label + " -> SKIP（该对象无编译服务）"); return; }

            Stopwatch sw = Stopwatch.StartNew();
            try
            {
                CompilerResult res = cp.Compile();
                string state = res.State.ToString();
                int secs = (int)sw.Elapsed.TotalSeconds;
                L("  COMPILE " + label + " -> " + state + "  " + secs + "s");
                int count = ReadCompilerMessages(res, label, 20);
                if (count == 0 && state != "Success")
                {
                    L("    （CompilerResult.Messages 为空）");
                }
                AddCompileState(label, state, count, secs);
            }
            catch (Exception ex)
            {
                string msg = Unwrap(ex);
                L("  COMPILE " + label + " -> FAIL: " + msg);
                AddCompileState(label, "FAIL", 0, (int)sw.Elapsed.TotalSeconds);
                _compileMessages.Add(new CompileMessage { Object = label, Severity = "FATAL", Path = "", Message = msg });
            }
        }

        private int ReadCompilerMessages(CompilerResult res, string label, int limit)
        {
            int total = 0;
            int shown = 0;
            foreach (CompilerResultMessage m in res.Messages)
            {
                total++;
                if (_compileMessages.Count < 5000)
                {
                    _compileMessages.Add(new CompileMessage
                    {
                        Object = label,
                        Severity = m.State.ToString(),
                        Path = m.Path ?? "",
                        Message = m.Description ?? ""
                    });
                }
                if (shown < limit)
                {
                    L("    MSG " + m.State + " " + m.Path + " :: " + m.Description);
                    shown++;
                }
            }
            if (total > limit)
            {
                L("    ... 另有 " + (total - limit) + " 条消息，完整清单见 compile-report.json");
            }
            return total;
        }

        // ---------------- 输出文件 ----------------

        private void WriteIndexCsv()
        {
            List<Row> sorted = new List<Row>(_rows);
            sorted.Sort(delegate(Row x, Row y)
            {
                int c = string.Compare(x.Kind, y.Kind, StringComparison.CurrentCultureIgnoreCase);
                if (c != 0) { return c; }
                c = string.Compare(x.Plc, y.Plc, StringComparison.CurrentCultureIgnoreCase);
                if (c != 0) { return c; }
                c = string.Compare(x.Group, y.Group, StringComparison.CurrentCultureIgnoreCase);
                if (c != 0) { return c; }
                return string.Compare(x.Name, y.Name, StringComparison.CurrentCultureIgnoreCase);
            });

            StringBuilder sb = new StringBuilder();
            sb.Append(CsvField("Kind")).Append(',').Append(CsvField("Plc")).Append(',').Append(CsvField("Group"))
              .Append(',').Append(CsvField("Name")).Append(',').Append(CsvField("Language")).Append(',')
              .Append(CsvField("File")).Append(',').Append(CsvField("Bytes")).Append(',').Append(CsvField("Error"))
              .Append("\r\n");
            foreach (Row r in sorted)
            {
                sb.Append(CsvField(r.Kind)).Append(',').Append(CsvField(r.Plc)).Append(',').Append(CsvField(r.Group))
                  .Append(',').Append(CsvField(r.Name)).Append(',').Append(CsvField(r.Language)).Append(',')
                  .Append(CsvField(r.File)).Append(',').Append(CsvField(r.Bytes.ToString(CultureInfo.InvariantCulture)))
                  .Append(',').Append(CsvField(r.Error)).Append("\r\n");
            }
            WriteText(Path.Combine(_o.Out, "index.csv"), sb.ToString());
        }

        private void WriteManifest()
        {
            List<IGrouping<string, Row>> byKind = _rows
                .GroupBy(r => r.Kind)
                .OrderBy(g => g.Key, StringComparer.CurrentCultureIgnoreCase)
                .ToList();

            StringBuilder sb = new StringBuilder();
            sb.Append("{\r\n");
            sb.Append("  \"mode\": ").Append(JsonString(_mode)).Append(",\r\n");
            sb.Append("  \"tia_version\": ").Append(JsonString(_tiaVersion)).Append(",\r\n");
            sb.Append("  \"dll\": ").Append(JsonString(_o.Dll)).Append(",\r\n");
            sb.Append("  \"project\": ").Append(JsonString(_projectName)).Append(",\r\n");
            sb.Append("  \"project_path\": ").Append(JsonString(_projectPath)).Append(",\r\n");
            sb.Append("  \"plcs\": [");
            for (int i = 0; i < _plcs.Count; i++)
            {
                if (i > 0) { sb.Append(", "); }
                sb.Append(JsonString(_plcs[i]));
            }
            sb.Append("],\r\n");
            sb.Append("  \"aml\": ").Append(JsonString(_amlState)).Append(",\r\n");
            sb.Append("  \"counts\": [\r\n");
            for (int i = 0; i < byKind.Count; i++)
            {
                IGrouping<string, Row> g = byKind[i];
                sb.Append("    {\"kind\": ").Append(JsonString(g.Key))
                  .Append(", \"total\": ").Append(g.Count().ToString(CultureInfo.InvariantCulture))
                  .Append(", \"failed\": ").Append(g.Count(r => r.Error.Length > 0).ToString(CultureInfo.InvariantCulture))
                  .Append("}");
                if (i < byKind.Count - 1) { sb.Append(","); }
                sb.Append("\r\n");
            }
            sb.Append("  ],\r\n");
            sb.Append("  \"total\": ").Append(_rows.Count.ToString(CultureInfo.InvariantCulture)).Append(",\r\n");
            sb.Append("  \"failed\": ").Append(_rows.Count(r => r.Error.Length > 0).ToString(CultureInfo.InvariantCulture)).Append(",\r\n");
            if (_compileStates.Count > 0)
            {
                sb.Append("  \"compile_report\": \"compile-report.json\",\r\n");
            }
            sb.Append("  \"elapsed_seconds\": ").Append(_total.Elapsed.TotalSeconds.ToString("0.0", CultureInfo.InvariantCulture)).Append("\r\n");
            sb.Append("}\r\n");
            WriteText(Path.Combine(_o.Out, "manifest.json"), sb.ToString());

            if (_compileStates.Count > 0)
            {
                WriteCompileReport();
            }
        }

        private void WriteCompileReport()
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("{\r\n");
            sb.Append("  \"generated\": ").Append(JsonString(DateTime.Now.ToString("s", CultureInfo.InvariantCulture))).Append(",\r\n");
            sb.Append("  \"mode\": ").Append(JsonString(_mode)).Append(",\r\n");
            sb.Append("  \"objects\": [");
            for (int i = 0; i < _compileStates.Count; i++)
            {
                CompileState s = _compileStates[i];
                if (i > 0) { sb.Append(","); }
                sb.Append("\r\n    {\"Object\": ").Append(JsonString(s.Object))
                  .Append(", \"State\": ").Append(JsonString(s.State))
                  .Append(", \"Messages\": ").Append(s.Messages.ToString(CultureInfo.InvariantCulture))
                  .Append(", \"Seconds\": ").Append(s.Seconds.ToString(CultureInfo.InvariantCulture))
                  .Append("}");
            }
            sb.Append("\r\n  ],\r\n");
            sb.Append("  \"messages\": [");
            for (int i = 0; i < _compileMessages.Count; i++)
            {
                CompileMessage m = _compileMessages[i];
                if (i > 0) { sb.Append(","); }
                sb.Append("\r\n    {\"Object\": ").Append(JsonString(m.Object))
                  .Append(", \"Severity\": ").Append(JsonString(m.Severity))
                  .Append(", \"Path\": ").Append(JsonString(m.Path))
                  .Append(", \"Message\": ").Append(JsonString(m.Message))
                  .Append("}");
            }
            sb.Append("\r\n  ]\r\n}\r\n");
            WriteText(Path.Combine(_o.Out, "compile-report.json"), sb.ToString());
            L("COMPILE: 明细 -> compile-report.json（对象 " + _compileStates.Count + "，消息 " + _compileMessages.Count + "）");
        }

        private void WriteExportLog()
        {
            WriteText(Path.Combine(_o.Out, "export-log.txt"), string.Join("\r\n", _log.ToArray()));
        }

        // ---------------- 工具 ----------------

        private void AddRow(string kind, string plc, string group, string name, string lang, string file, long bytes, string error)
        {
            _rows.Add(new Row
            {
                Kind = kind, Plc = plc, Group = group, Name = name,
                Language = lang, File = file, Bytes = bytes, Error = error ?? ""
            });
        }

        private void AddCompileState(string label, string state, int messages, int seconds)
        {
            _compileStates.Add(new CompileState { Object = label, State = state, Messages = messages, Seconds = seconds });
        }

        private void L(string s)
        {
            _log.Add(s);
            Console.WriteLine(s);
        }

        private static string Unwrap(Exception ex)
        {
            Exception e = ex;
            while (e.InnerException != null) { e = e.InnerException; }
            return e.Message;
        }

        // 编译时引用的 Openness 版本与运行时 --dll 不一致时给出明确警告（纯元数据，不加载类型）
        private void WarnOnVersionMismatch(Assembly loaded)
        {
            try
            {
                Version expected = null;
                foreach (AssemblyName r in Assembly.GetExecutingAssembly().GetReferencedAssemblies())
                {
                    if (r.Name == "Siemens.Engineering") { expected = r.Version; break; }
                }
                if (expected != null && loaded.GetName().Version.Major != expected.Major)
                {
                    L("WARN: 本 exe 按 Openness " + expected + " 编译，当前 --dll 为 " + loaded.GetName().Version
                        + "；请用 build.ps1 -Dll 对应的程序集重新编译，否则可能在解析类型时失败");
                }
            }
            catch { }
        }

        private static string FormatSeconds(string format, double seconds)
        {
            return string.Format(CultureInfo.InvariantCulture, format, seconds);
        }

        internal static string SafeName(string n)
        {
            if (string.IsNullOrWhiteSpace(n)) { return "_"; }
            return Regex.Replace(n, "[\\\\/:*?\"<>|]", "_").Trim();
        }

        internal static string CsvField(string s)
        {
            return "\"" + (s ?? "").Replace("\"", "\"\"") + "\"";
        }

        internal static string JsonString(string s)
        {
            if (s == null) { return "null"; }
            StringBuilder sb = new StringBuilder("\"");
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (c < 0x20) { sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture)); }
                        else { sb.Append(c); }
                        break;
                }
            }
            return sb.Append('"').ToString();
        }

        private static void WriteText(string path, string text)
        {
            System.IO.File.WriteAllText(path, text, new UTF8Encoding(true));
        }

        private static Assembly ResolveSibling(string dir, string name)
        {
            try
            {
                if (string.IsNullOrEmpty(dir)) { return null; }
                string simple = new AssemblyName(name).Name;
                string candidate = Path.Combine(dir, simple + ".dll");
                if (System.IO.File.Exists(candidate)) { return Assembly.LoadFrom(candidate); }
            }
            catch { }
            return null;
        }

        private static void CollectSoftware(DeviceItem item, List<Software> found, HashSet<string> seen)
        {
            try
            {
                SoftwareContainer container = item.GetService<SoftwareContainer>();
                if (container != null && container.Software != null)
                {
                    Software s = container.Software;
                    string key = s.GetType().FullName + "|" + s.Name;
                    if (seen.Add(key)) { found.Add(s); }
                }
            }
            catch { }
            try
            {
                foreach (DeviceItem child in item.Items)
                {
                    CollectSoftware(child, found, seen);
                }
            }
            catch { }
        }

        // PS 的 -like 语义：* 任意串，? 单字符，不区分大小写
        internal static bool WildcardMatch(string pattern, string text)
        {
            string rx = "^" + Regex.Escape(pattern ?? "").Replace("\\*", ".*").Replace("\\?", ".") + "$";
            return Regex.IsMatch(text ?? "", rx, RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        }
    }

    // 不依赖 Openness：可在无 TIA 的机器上验证基础行为
    internal static class SelfTest
    {
        private static int _pass;
        private static int _fail;

        public static int Run()
        {
            _pass = 0;
            _fail = 0;

            string bad = Exporter.SafeName("a/b:c*d?e\"f<g>h|i");
            Check("SafeName 非法字符", bad == "a_b_c_d_e_f_g_h_i", bad);
            Check("SafeName 空串", Exporter.SafeName("   ") == "_", Exporter.SafeName("   "));
            string cn = "05.UserProgram【工位程序】";
            Check("SafeName 保留中文", Exporter.SafeName(cn) == cn, Exporter.SafeName(cn));

            Options o = Options.Parse(new[] { "--dll", "x.dll", "--out", "y", "--compile", "--plc", "*PLC19*" });
            Check("参数解析", o.Dll == "x.dll" && o.Out == "y" && o.Compile && o.Plc == "*PLC19*", "dll=" + o.Dll);

            bool threw = false;
            try { Options.Parse(new[] { "--out", "y" }); } catch (ArgumentException) { threw = true; }
            Check("缺少 --dll 应报错", threw, "未抛异常");

            threw = false;
            try { Options.Parse(new[] { "--dll", "x", "--out", "y", "--bogus" }); } catch (ArgumentException) { threw = true; }
            Check("未知参数应报错", threw, "未抛异常");

            Check("CSV 字段加引号", Exporter.CsvField("Kind") == "\"Kind\"", Exporter.CsvField("Kind"));
            Check("CSV 引号转义", Exporter.CsvField("a\"b") == "\"a\"\"b\"", Exporter.CsvField("a\"b"));

            string json = Exporter.JsonString("a\"b\u0001");
            Check("JSON 转义", json == "\"a\\\"b\\u0001\"", json);

            Check("通配符 *PLC19*", Exporter.WildcardMatch("*PLC19*", "QrSicar_RF010-PLC19-CN"), "不匹配");
            Check("通配符 精确", !Exporter.WildcardMatch("ABC", "ABCD"), "误匹配");
            Check("通配符 ?", Exporter.WildcardMatch("AB?", "ABC"), "不匹配");

            bool bomOk = false;
            try
            {
                string tmp = Path.Combine(Path.GetTempPath(), "tiaexport-selftest-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(tmp);
                System.IO.File.WriteAllText(Path.Combine(tmp, "a.txt"), "x", new UTF8Encoding(true));
                byte[] head = System.IO.File.ReadAllBytes(Path.Combine(tmp, "a.txt"));
                bomOk = head.Length == 4 && head[0] == 0xEF && head[1] == 0xBB && head[2] == 0xBF;
                Directory.Delete(tmp, true);
            }
            catch { bomOk = false; }
            Check("UTF-8 BOM 写入", bomOk, "BOM 缺失或读写失败");

            Console.WriteLine(_fail == 0
                ? "SELFTEST OK " + _pass + "/" + (_pass + _fail)
                : "SELFTEST FAILED " + _fail + "/" + (_pass + _fail));
            return _fail == 0 ? 0 : 1;
        }

        private static void Check(string name, bool ok, string detail)
        {
            if (ok)
            {
                _pass++;
                Console.WriteLine("PASS " + name);
            }
            else
            {
                _fail++;
                Console.WriteLine("FAIL " + name + " :: " + detail);
            }
        }
    }
}
