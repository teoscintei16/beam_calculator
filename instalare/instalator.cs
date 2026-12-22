// Fereastra instalatorului. Compilată cu programul în ea este instalatorul; fără el, dezinstalatorul.
// Fără fereastră: /tacut, cu /folder:"C:\...", /fara-desktop, /fara-fisiere, /numai-fisiere (fără scurtături și registru).
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows.Forms;

static class Instalator
{
    static readonly bool INSTALEAZA = Assembly.GetExecutingAssembly().GetManifestResourceNames().Contains("continut.zip");

    [STAThread]
    static int Main(string[] a)
    {
        string folder = a.Where(x => x.StartsWith("/folder:")).Select(x => x.Substring(8)).FirstOrDefault();
        bool tacut = a.Contains("/tacut");
        if (!INSTALEAZA && folder == null) return PornesteCopia(a);
        folder = Path.GetFullPath(folder ?? Fisiere.FolderImplicit);
        Application.EnableVisualStyles();
        try
        {
            if (!tacut) { Application.Run(new Fereastra(folder, INSTALEAZA)); return Fereastra.Cod; }
            Ruleaza(folder, a.Contains("/numai-fisiere"), string.Join(" ", a.Where(x => x.StartsWith("/fara-")).Select(x => "--" + x.Substring(1))), p => { });
            return 0;
        }
        catch (EroareInstalare e) { Console.Error.WriteLine(e.Message); return 1; }
        finally { if (!INSTALEAZA) StergeCopia(); }
    }

    public static void Ruleaza(string folder, bool numaiFisiere, string optiuni, Action<int> procent)
    {
        if (INSTALEAZA)
        {
            Fisiere.Instaleaza(folder, procent);
            if (!numaiFisiere) Fisiere.Windows(folder, "inregistreaza", optiuni);
            return;
        }
        Fisiere.VerificaOprit(folder);
        if (!numaiFisiere) Fisiere.Windows(folder, "scoate", "");
        Fisiere.Dezinstaleaza(folder);
    }

    /// Dezinstalatorul nu se poate șterge cât rulează, așa că lucrează dintr-o copie din folderul temporar.
    static int PornesteCopia(string[] a)
    {
        string eu = Assembly.GetExecutingAssembly().Location;
        string copie = Path.Combine(Path.GetTempPath(), "Grinzi-dezinstalare-" + Process.GetCurrentProcess().Id + ".exe");
        File.Copy(eu, copie, true);
        var p = Process.Start(new ProcessStartInfo(copie, string.Join(" ", a) + " \"/folder:" + Path.GetDirectoryName(eu) + "\"") { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
        return p == null ? 1 : 0;
    }

    static void StergeCopia()
    {
        string eu = Assembly.GetExecutingAssembly().Location;
        if (!Path.GetFileName(eu).StartsWith("Grinzi-dezinstalare-")) return;
        Process.Start(new ProcessStartInfo("cmd.exe", "/c ping -n 3 127.0.0.1 >nul & del \"" + eu + "\"") { UseShellExecute = false, CreateNoWindow = true });
    }
}

class Fereastra : Form
{
    public static int Cod = 1;  // 1 = închisă fără să termine
    static readonly Color FUNDAL = Color.FromArgb(23, 24, 26), CAMP = Color.FromArgb(38, 40, 43), TEXT = Color.FromArgb(236, 237, 238), STINS = Color.FromArgb(150, 154, 160);
    readonly bool instaleaza;
    readonly Label mesaj = new Label(), cale = new Label();
    readonly CheckBox desktop = new CheckBox(), fisiere = new CheckBox();
    readonly Button alege = new Button(), porneste = new Button();
    readonly Panel bara = new Panel(), plin = new Panel();
    string folder;
    Action laApasare;

    public Fereastra(string folder, bool instaleaza)
    {
        this.folder = folder;
        this.instaleaza = instaleaza;
        string versiune = Assembly.GetExecutingAssembly().GetName().Version.ToString(3);
        laApasare = Lucreaza;
        SuspendLayout();
        Text = instaleaza ? "Instalare Grinzi" : "Dezinstalare Grinzi";
        Font = new Font("Segoe UI", 9.5f);
        AutoScaleDimensions = new SizeF(96, 96);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(480, 300);
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = FUNDAL;
        ForeColor = TEXT;

        Controls.Add(new Label { Text = "Grinzi", Font = new Font("Segoe UI Semibold", 20f), Bounds = new Rectangle(28, 22, 300, 44) });
        Controls.Add(new Label { Text = "versiunea " + versiune, ForeColor = STINS, Bounds = new Rectangle(31, 66, 300, 22) });
        mesaj.Bounds = new Rectangle(31, 100, 420, 44);
        mesaj.Text = instaleaza ? "Calculul grinzilor din beton armat, pentru utilizatorul curent."
                                : "Se șterge programul. Proiectele și setările tale rămân.";
        Controls.Add(mesaj);
        if (instaleaza)
        {
            cale.SetBounds(32, 146, 320, 28);
            cale.BackColor = CAMP;
            cale.TextAlign = ContentAlignment.MiddleLeft;
            cale.AutoEllipsis = true;
            cale.Text = " " + folder;
            Buton(alege, "Alt folder", new Rectangle(360, 146, 92, 28), false);
            alege.Click += (s, e) => Alege();
            Bifa(desktop, "Scurtătură pe desktop", 184);
            Bifa(fisiere, "Deschide fișierele .grinzi cu programul", 208);
            Controls.AddRange(new Control[] { cale, alege, desktop, fisiere });
        }
        Buton(porneste, instaleaza ? "Instalează" : "Dezinstalează", new Rectangle(332, 248, 120, 32), true);
        porneste.Click += (s, e) => laApasare();
        bara.SetBounds(32, 262, 280, 4);
        bara.BackColor = CAMP;
        bara.Visible = false;
        plin.SetBounds(0, 0, 0, 4);
        plin.BackColor = TEXT;
        bara.Controls.Add(plin);
        Controls.AddRange(new Control[] { porneste, bara });
        AcceptButton = porneste;
        ResumeLayout(false);
        PerformLayout();
    }

    static void Buton(Button b, string text, Rectangle loc, bool principal)
    {
        b.Text = text;
        b.Bounds = loc;
        b.FlatStyle = FlatStyle.Flat;
        b.FlatAppearance.BorderSize = principal ? 0 : 1;
        b.FlatAppearance.BorderColor = Color.FromArgb(70, 73, 78);
        b.BackColor = principal ? TEXT : FUNDAL;
        b.ForeColor = principal ? FUNDAL : TEXT;
    }

    static void Bifa(CheckBox c, string text, int y)
    {
        c.Text = text;
        c.Checked = true;
        c.Bounds = new Rectangle(32, y, 400, 24);
    }

    void Alege()
    {
        using (var d = new FolderBrowserDialog { Description = "Programul se instalează într-un folder „Grinzi” din cel ales." })
            if (d.ShowDialog(this) == DialogResult.OK) cale.Text = " " + (folder = Path.Combine(d.SelectedPath, "Grinzi"));
    }

    async void Lucreaza()
    {
        foreach (Control c in new Control[] { alege, desktop, fisiere, porneste }) c.Enabled = false;
        ControlBox = false;
        bara.Visible = true;
        mesaj.Text = instaleaza ? "Se instalează…" : "Se șterge…";
        string optiuni = (desktop.Checked ? "" : "--fara-desktop ") + (fisiere.Checked ? "" : "--fara-fisiere");
        var progres = new Progress<int>(p => plin.Width = bara.Width * p / 100);
        try
        {
            await Task.Run(() => Instalator.Ruleaza(folder, false, optiuni, ((IProgress<int>)progres).Report));
            Cod = 0;
            mesaj.Text = instaleaza ? "Gata. Programul este și în meniul Start." : "Programul a fost șters.";
            porneste.Text = instaleaza ? "Pornește Grinzi" : "Închide";
            laApasare = () => { if (instaleaza) Process.Start(Path.Combine(folder, Fisiere.PROGRAM)); Close(); };
        }
        catch (Exception e)
        {
            mesaj.Text = instaleaza ? "Instalarea nu s-a terminat." : "Programul nu a fost șters.";
            MessageBox.Show(this, e.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            foreach (Control c in new Control[] { alege, desktop, fisiere }) c.Enabled = true;
        }
        bara.Visible = false;
        ControlBox = porneste.Enabled = true;
    }
}
