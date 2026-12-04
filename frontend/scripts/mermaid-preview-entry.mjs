import mermaid from 'mermaid';

const root = document.createElement('main');
root.style.cssText = 'margin:0;padding:12px;pointer-events:none';
document.body.style.margin = '0';
document.body.append(root);

async function renderSource(event) {
  if (event.source !== window.parent || event.data?.kind !== 'architecture-mermaid-source') return;
  const { source, dark } = event.data;
  if (typeof source !== 'string') return;
  window.removeEventListener('message', renderSource);
  document.body.style.backgroundColor = dark ? '#111827' : '#ffffff';

  try {
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: 'strict',
      suppressErrorRendering: true,
      htmlLabels: false,
      theme: dark ? 'dark' : 'default',
      secure: [...mermaid.mermaidAPI.defaultConfig.secure, 'htmlLabels', 'dompurifyConfig'],
    });
    await mermaid.parse(source);
    const { svg } = await mermaid.render('architecture_mermaid', source);
    root.innerHTML = svg;
    const rendered = root.querySelector('svg');
    if (!rendered) throw new Error('Mermaid did not return a diagram.');
    rendered.style.display = 'block';
    rendered.style.marginInline = 'auto';
    rendered.style.maxWidth = '100%';
    root.querySelectorAll('a').forEach(link => {
      link.removeAttribute('href');
      link.removeAttribute('xlink:href');
    });
    window.parent.postMessage({
      kind: 'architecture-mermaid-rendered',
      height: Math.ceil(root.getBoundingClientRect().height),
    }, event.origin);
  } catch (error) {
    window.parent.postMessage({
      kind: 'architecture-mermaid-rendered',
      error: String(error?.message || 'Mermaid could not render this diagram.').slice(0, 700),
    }, event.origin);
  }
}

window.addEventListener('message', renderSource);
