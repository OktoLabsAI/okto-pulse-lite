import './mermaid-parser-encoding.mjs';
import mermaid from 'mermaid';

mermaid.initialize({ startOnLoad: false, suppressErrorRendering: true, securityLevel: 'strict' });

// The server calls this with text in a JavaScript isolate without a DOM or network.
// This instance never renders markup. The browser uses Mermaid's real sanitization.
globalThis.validatePulseMermaid = async (source) => {
  try {
    await mermaid.parse(source);
    return null;
  } catch (error) {
    return String(error?.message ?? 'Invalid Mermaid syntax').split(/\r?\n/, 1)[0].slice(0, 240);
  }
};
