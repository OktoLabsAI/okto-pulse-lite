// Mermaid's grammar runtime expects Web Encoding APIs. The parser isolate
// supplies the UTF-8 encoder and the ASCII/UTF-8 decoder used by that runtime.
class TextEncoder {
  encode(value = '') {
    const encoded = encodeURIComponent(String(value).toWellFormed());
    const bytes = [];
    for (let index = 0; index < encoded.length; index += 1) {
      if (encoded[index] === '%') {
        bytes.push(Number.parseInt(encoded.slice(index + 1, index + 3), 16));
        index += 2;
      } else {
        bytes.push(encoded.charCodeAt(index));
      }
    }
    return Uint8Array.from(bytes);
  }
}

class TextDecoder {
  constructor(encoding = 'utf-8') {
    this.encoding = encoding.toLowerCase();
  }

  decode(input = new Uint8Array()) {
    const bytes = input instanceof Uint8Array ? input : new Uint8Array(input);
    if (this.encoding === 'ascii') {
      return Array.from(bytes, value => String.fromCharCode(value)).join('');
    }
    const escaped = Array.from(bytes, value => '%' + value.toString(16).padStart(2, '0')).join('');
    return decodeURIComponent(escaped);
  }
}

globalThis.TextEncoder ??= TextEncoder;
globalThis.TextDecoder ??= TextDecoder;
