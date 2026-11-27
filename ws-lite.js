'use strict';

const crypto = require('crypto');
const EventEmitter = require('events');

const WS_MAGIC = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11';

/**
 * Lightweight, zero-dependency RFC 6455 WebSocket connection wrapper.
 */
class WebSocketConnection extends EventEmitter {
  constructor(socket, req) {
    super();
    this.socket = socket;
    this.req = req;
    this.readyState = 1; // OPEN
    this.buffer = Buffer.alloc(0);
    this.fragments = [];
    this.fragmentOpcode = null;
    this.isAlive = true;

    socket.on('data', (chunk) => this._onData(chunk));
    socket.on('close', () => this._cleanup());
    socket.on('error', (err) => {
      this.emit('error', err);
      this._cleanup();
    });
  }

  _onData(chunk) {
    this.buffer = Buffer.concat([this.buffer, chunk]);
    while (this.buffer.length >= 2) {
      const firstByte = this.buffer[0];
      const secondByte = this.buffer[1];
      const fin = (firstByte & 0x80) !== 0;
      const opcode = firstByte & 0x0f;
      const masked = (secondByte & 0x80) !== 0;
      let payloadLen = secondByte & 0x7f;
      let offset = 2;

      if (payloadLen === 126) {
        if (this.buffer.length < offset + 2) return;
        payloadLen = this.buffer.readUInt16BE(offset);
        offset += 2;
      } else if (payloadLen === 127) {
        if (this.buffer.length < offset + 8) return;
        const high = this.buffer.readUInt32BE(offset);
        const low = this.buffer.readUInt32BE(offset + 4);
        payloadLen = high * 0x100000000 + low;
        offset += 8;
      }

      let maskKey = null;
      if (masked) {
        if (this.buffer.length < offset + 4) return;
        maskKey = this.buffer.subarray(offset, offset + 4);
        offset += 4;
      }

      if (this.buffer.length < offset + payloadLen) return;

      const payload = Buffer.from(this.buffer.subarray(offset, offset + payloadLen));
      this.buffer = this.buffer.subarray(offset + payloadLen);

      if (masked && maskKey) {
        for (let i = 0; i < payload.length; i++) {
          payload[i] ^= maskKey[i & 3];
        }
      }

      this._handleFrame(fin, opcode, payload);
    }
  }

  _handleFrame(fin, opcode, payload) {
    // Control frames
    if (opcode === 0x8) {
      // Close
      this.close();
      return;
    }
    if (opcode === 0x9) {
      // Ping -> Pong
      this._writeFrame(0xA, payload);
      return;
    }
    if (opcode === 0xA) {
      // Pong
      this.isAlive = true;
      return;
    }

    // Data frames (text 0x1, binary 0x2, continuation 0x0)
    if (opcode === 0x1 || opcode === 0x2) {
      this.fragmentOpcode = opcode;
      this.fragments = [payload];
    } else if (opcode === 0x0 && this.fragmentOpcode !== null) {
      this.fragments.push(payload);
    } else {
      return;
    }

    if (fin) {
      const fullPayload = Buffer.concat(this.fragments);
      const finalOpcode = this.fragmentOpcode;
      this.fragments = [];
      this.fragmentOpcode = null;
      if (finalOpcode === 0x1) {
        this.emit('message', fullPayload.toString('utf8'));
      } else {
        this.emit('message', fullPayload);
      }
    }
  }

  _writeFrame(opcode, dataBuf) {
    if (this.readyState !== 1 || this.socket.destroyed) return;
    const len = dataBuf.length;
    let header;
    if (len < 126) {
      header = Buffer.alloc(2);
      header[0] = 0x80 | opcode;
      header[1] = len;
    } else if (len < 65536) {
      header = Buffer.alloc(4);
      header[0] = 0x80 | opcode;
      header[1] = 126;
      header.writeUInt16BE(len, 2);
    } else {
      header = Buffer.alloc(10);
      header[0] = 0x80 | opcode;
      header[1] = 127;
      header.writeUInt32BE(Math.floor(len / 0x100000000), 2);
      header.writeUInt32BE(len >>> 0, 6);
    }
    try {
      this.socket.write(Buffer.concat([header, dataBuf]));
    } catch {
      this._cleanup();
    }
  }

  send(data) {
    const buf = Buffer.isBuffer(data) ? data : Buffer.from(String(data), 'utf8');
    const opcode = Buffer.isBuffer(data) ? 0x2 : 0x1;
    this._writeFrame(opcode, buf);
  }

  ping() {
    this._writeFrame(0x9, Buffer.alloc(0));
  }

  close() {
    if (this.readyState !== 1) return;
    this.readyState = 3;
    try {
      this._writeFrame(0x8, Buffer.alloc(0));
      this.socket.end();
    } catch {
      // ignore
    }
    this._cleanup();
  }

  _cleanup() {
    if (this.readyState === 3 && this._cleaned) return;
    this.readyState = 3;
    this._cleaned = true;
    this.emit('close');
  }
}

/**
 * Attach a WebSocket upgrade handler to an existing Node http.Server.
 */
class WebSocketServer extends EventEmitter {
  constructor(httpServer, { path = '/ws' } = {}) {
    super();
    this.path = path;
    this.clients = new Set();

    httpServer.on('upgrade', (req, socket, head) => {
      const urlObj = new URL(req.url, 'http://127.0.0.1');
      if (urlObj.pathname !== this.path) {
        socket.destroy();
        return;
      }

      const key = req.headers['sec-websocket-key'];
      if (!key) {
        socket.write('HTTP/1.1 400 Bad Request\r\n\r\n');
        socket.destroy();
        return;
      }

      const accept = crypto
        .createHash('sha1')
        .update(key + WS_MAGIC)
        .digest('base64');

      const responseHeaders = [
        'HTTP/1.1 101 Switching Protocols',
        'Upgrade: websocket',
        'Connection: Upgrade',
        `Sec-WebSocket-Accept: ${accept}`,
        '\r\n',
      ];
      socket.write(responseHeaders.join('\r\n'));

      const ws = new WebSocketConnection(socket, req);
      this.clients.add(ws);
      ws.on('close', () => this.clients.delete(ws));

      if (head && head.length > 0) {
        ws._onData(head);
      }

      this.emit('connection', ws, req, urlObj);
    });

    // Heartbeat to detect stale connections
    this._heartbeat = setInterval(() => {
      for (const ws of this.clients) {
        if (!ws.isAlive) {
          ws.close();
          continue;
        }
        ws.isAlive = false;
        ws.ping();
      }
    }, 25000);
    this._heartbeat.unref();
  }

  close() {
    clearInterval(this._heartbeat);
    for (const ws of this.clients) {
      ws.close();
    }
  }
}

module.exports = { WebSocketServer, WebSocketConnection };
