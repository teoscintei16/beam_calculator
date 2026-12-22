// Operațiile pe fișiere ale instalatorului. Folderul programului are numai numele din NUMELE_NOASTRE;
// orice altceva se găsește acolo e al utilizatorului și nu se atinge.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;

class EroareInstalare : Exception { public EroareInstalare(string mesaj) : base(mesaj) { } }

static class Fisiere
{
    public const string PROGRAM = "Grinzi.exe", DEZINSTALARE = "Dezinstaleaza.exe";
    static readonly string[] NUMELE_NOASTRE = { "python", "program", PROGRAM, DEZINSTALARE };
    const string NOU = ".grinzi-nou", VECHI = ".grinzi-vechi";

    public static string FolderImplicit
    {
        get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Grinzi"); }
    }

    public static bool Instalat(string folder) { return File.Exists(Path.Combine(folder, PROGRAM)); }

    /// Despachetează lângă versiunea veche, apoi le schimbă între ele: o instalare întreruptă o lasă pe cea veche întreagă.
    public static void Instaleaza(string folder, Action<int> procent)
    {
        if (!Instalat(folder) && NUMELE_NOASTRE.Any(n => Exista(Path.Combine(folder, n))))
            throw new EroareInstalare("Folderul conține deja alte fișiere cu numele folosite de program. Alege alt folder.");
        string nou = Path.Combine(folder, NOU), vechi = Path.Combine(folder, VECHI);
        Sterge(nou);
        Sterge(vechi);
        Directory.CreateDirectory(nou);
        Directory.CreateDirectory(vechi);
        var mutate = new List<string[]>();
        try
        {
            Despacheteaza(nou, procent);
            foreach (string nume in NUMELE_NOASTRE)
            {
                string aici = Path.Combine(folder, nume);
                if (Exista(aici)) Muta(aici, Path.Combine(vechi, nume), mutate);
                Muta(Path.Combine(nou, nume), aici, mutate);
            }
        }
        catch (Exception e)
        {
            foreach (var m in Enumerable.Reverse(mutate)) Directory.Move(m[1], m[0]);
            Sterge(nou);
            Sterge(vechi);
            if (e is IOException || e is UnauthorizedAccessException)
                throw new EroareInstalare("Fișierele nu au putut fi scrise. Dacă Grinzi este pornit, închide-l și încearcă din nou.\n\n" + e.Message);
            throw;
        }
        Sterge(nou);
        Sterge(vechi);
    }

    /// Redenumirea nu reușește cât timp un fișier din folder e folosit, deci spune dacă programul e pornit.
    public static void VerificaOprit(string folder)
    {
        if (!Instalat(folder)) throw new EroareInstalare("Grinzi nu este instalat în " + folder + ".");
        string python = Path.Combine(folder, "python"), scos = Path.Combine(folder, VECHI);
        try { Sterge(scos); Directory.Move(python, scos); Directory.Move(scos, python); }
        catch (IOException) { throw new EroareInstalare("Grinzi este pornit. Închide-l și încearcă din nou."); }
    }

    public static void Dezinstaleaza(string folder)
    {
        foreach (string nume in NUMELE_NOASTRE) Sterge(Path.Combine(folder, nume));
        if (!Directory.EnumerateFileSystemEntries(folder).Any()) Directory.Delete(folder);
    }

    /// Partea din Windows (scurtături, *.grinzi, lista de aplicații) e în Python: beam_calculator/desktop/instalare.py.
    public static void Windows(string folder, string actiune, string optiuni)
    {
        var p = Process.Start(new ProcessStartInfo(Path.Combine(folder, "python", "pythonw.exe"),
            "-B -m beam_calculator.desktop.instalare " + actiune + " \"" + folder + "\" " + optiuni) { UseShellExecute = false });
        p.WaitForExit();
        if (p.ExitCode != 0) throw new EroareInstalare("Scurtăturile nu au putut fi " + (actiune == "scoate" ? "șterse." : "create."));
    }

    static void Despacheteaza(string folder, Action<int> procent)
    {
        using (var flux = Assembly.GetExecutingAssembly().GetManifestResourceStream("continut.zip"))
        using (var arhiva = new ZipArchive(flux, ZipArchiveMode.Read))
        {
            int gata = 0;
            foreach (var f in arhiva.Entries)
            {
                string cale = Path.Combine(folder, f.FullName);
                Directory.CreateDirectory(Path.GetDirectoryName(cale));
                f.ExtractToFile(cale, true);
                procent(++gata * 100 / arhiva.Entries.Count);
            }
        }
    }

    static bool Exista(string cale) { return File.Exists(cale) || Directory.Exists(cale); }

    static void Muta(string de_la, string la, List<string[]> mutate)
    {
        Directory.Move(de_la, la);  // merge și pentru fișiere
        mutate.Add(new[] { de_la, la });
    }

    static void Sterge(string cale)
    {
        if (Directory.Exists(cale)) Directory.Delete(cale, true);
        else if (File.Exists(cale)) File.Delete(cale);
    }
}
