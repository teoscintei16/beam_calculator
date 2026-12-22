/** Asistentul AI (MCP): ce face și configurarea de copiat în client. Apare numai cu modulul pornit. */
import { Copy } from 'lucide-react';
import { useOperatie } from '@/api/folosire';
import { anunta } from '@/comune/notificari';
import { Buton, Card, Eroare, Incarcare } from '@/comune/ui';

async function copiaza(text: string) {
  try {
    await navigator.clipboard.writeText(text);
    anunta('Copiat.');
  } catch {
    anunta('Copierea nu a mers. Selectează textul și apasă Ctrl+C.', { fel: 'eroare' });
  }
}

export function SectiuneMcp() {
  const { data, error } = useOperatie('mcp.configurare', {});
  if (error) return <Eroare mesaj={error.message} />;
  if (!data) return <Incarcare eticheta="Se pregătește configurarea" />;
  return (
    <Card titlu="Asistent AI (MCP)">
      <p>
        Un asistent AI (Claude Code, Claude Desktop sau alt client MCP) poate citi și modifica proiectele prin
        serverul „grinzi”, cu aceleași comenzi ca linia de comandă. Serverul îl pornește clientul, după
        configurarea de mai jos.
      </p>
      {!data.sdk_instalat && (
        <p role="alert">Lipsește pachetul „mcp”. Instalează-l cu: python -m pip install mcp</p>
      )}
      <Bloc titlu="Claude Code" text={data.claude_code} />
      <Bloc titlu="Claude Desktop (claude_desktop_config.json)" text={data.claude_desktop} />
    </Card>
  );
}

function Bloc({ titlu, text }: { titlu: string; text: string }) {
  return (
    <div className="setari-bloc">
      <div>
        <strong>{titlu}</strong>
        <Buton
          mic
          pictograma={<Copy size={13} />}
          aria-label={`Copiază: ${titlu}`}
          onClick={() => void copiaza(text)}
        >
          Copiază
        </Buton>
      </div>
      <pre tabIndex={0}>{text}</pre>
    </div>
  );
}
