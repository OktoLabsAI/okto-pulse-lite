import { useEffect, useRef, useState } from 'react';
import previewScript from './mermaid-preview.generated.js?url';

function previewDocument(): string {
  const scriptUrl = new URL(previewScript, window.location.href).href;
  return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src ${scriptUrl}; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
    </head><body><script src="${scriptUrl}"></script></body></html>`;
}

export function ArchitectureMermaidPreview({ source, dark }: { source: string; dark: boolean }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [srcDoc] = useState(previewDocument);
  const [height, setHeight] = useState(0);
  const [error, setError] = useState('');

  useEffect(() => {
    const expiry = window.setTimeout(() => setError('The Mermaid preview did not respond.'), 12_000);
    const onMessage = (event: MessageEvent) => {
      if (
        event.origin !== 'null'
        || event.source !== frame.current?.contentWindow
        || event.data?.kind !== 'architecture-mermaid-rendered'
      ) return;
      window.clearTimeout(expiry);
      if (typeof event.data.error === 'string') {
        setError(event.data.error.slice(0, 700));
      } else if (typeof event.data.height === 'number' && Number.isFinite(event.data.height)) {
        setError('');
        setHeight(Math.max(80, event.data.height));
      }
    };
    window.addEventListener('message', onMessage);
    return () => {
      window.clearTimeout(expiry);
      window.removeEventListener('message', onMessage);
    };
  }, []);

  return (
    <>
      {error ? (
        <div role="alert" className="mt-2 rounded border border-red-300 p-3 text-xs text-red-700 dark:border-red-900 dark:text-red-300">
          <p className="font-medium">Mermaid preview could not render</p>
          <p className="whitespace-pre-wrap">{error}</p>
        </div>
      ) : height === 0 && (
        <p role="status" className="p-3 text-xs text-gray-500">Rendering Mermaid…</p>
      )}
      <iframe
        ref={frame}
        title="Mermaid preview"
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        srcDoc={srcDoc}
        onLoad={() => frame.current?.contentWindow?.postMessage(
          { kind: 'architecture-mermaid-source', source, dark }, '*',
        )}
        className="w-full border-0"
        style={{ height, visibility: height && !error ? 'visible' : 'hidden' }}
      />
    </>
  );
}
