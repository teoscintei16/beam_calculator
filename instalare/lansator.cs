// Grinzi.exe: pornește programul cu Python-ul de lângă el, fără fereastră de consolă.
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Windows.Forms;

static class Lansator
{
    static int Main(string[] argumente)
    {
        string aici = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(aici, "python", "pythonw.exe");
        // -B: nimic nu se scrie în folderul programului
        string linie = "-B -m beam_calculator.desktop " + string.Join(" ", argumente.Select(a => "\"" + a.TrimEnd('\\') + "\""));
        try
        {
            Process.Start(new ProcessStartInfo(python, linie) { UseShellExecute = false });
            return 0;
        }
        catch (Exception e)
        {
            MessageBox.Show("Programul nu a putut porni: " + e.Message + "\n\nReinstalează Grinzi.", "Grinzi",
                            MessageBoxButtons.OK, MessageBoxIcon.Warning);
            return 1;
        }
    }
}
