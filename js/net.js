// Shared networking layer for screen (index.html) and phone remotes (remote.html).
// Primary transport: WebRTC DataChannels via PeerJS (peerjs@1.5.4).
// Automatic fallback: MQTT over WSS (mqtt@5.10.1 via HiveMQ public broker) if PeerJS
// does not connect within 8s (e.g., university Wi-Fi blocking WebRTC).

import { CONFIG } from './config.js';

function randomId(len = 6) {
  return Math.random().toString(36).slice(2, 2 + len);
}

export function generateRoomCode() {
  return String(Math.floor(1000 + Math.random() * 9000));
}

/**
 * Screen-side host: accepts connections over PeerJS AND passively listens on MQTT
 * so a remote that falls back to MQTT can always reach the screen.
 */
export class ScreenHost {
  constructor(roomCode, { onMessage, onStatus, onClientsChange } = {}) {
    this.roomCode = roomCode;
    this.peerId = `${CONFIG.net.peerPrefix}${roomCode}`;
    this.mqttTopic = `${CONFIG.net.mqttTopicPrefix}${roomCode}`;
    this.onMessage = onMessage || (() => {});
    this.onStatus = onStatus || (() => {});
    this.onClientsChange = onClientsChange || (() => {});

    this.peer = null;
    this.conns = new Map(); // peerId -> DataConnection
    this.clientRoles = new Map(); // clientId -> 'I' | 'D'
    this.mqttClient = null;
    this.peerReady = false;
    this.mqttReady = false;
    this.destroyed = false;
    this._reconnectTimer = null;
  }

  start() {
    this._startPeer();
    this._startMqtt();
  }

  _emitStatus() {
    const mode = this.peerReady
      ? (this.mqttReady ? 'peer+mqtt' : 'peer')
      : (this.mqttReady ? 'mqtt' : 'connecting');
    this.onStatus({
      connected: this.peerReady || this.mqttReady,
      mode,
      roomCode: this.roomCode,
      clients: this.getConnectedRoles(),
    });
  }

  getConnectedRoles() {
    return Array.from(new Set(this.clientRoles.values()));
  }

  _registerClientRole(clientId, role) {
    if (role !== 'I' && role !== 'D') return;
    this.clientRoles.set(clientId, role);
    this.onClientsChange(this.getConnectedRoles());
    this._emitStatus();
  }

  _startPeer() {
    if (this.destroyed || typeof window.Peer === 'undefined') {
      return;
    }
    try {
      if (this.peer) {
        try { this.peer.destroy(); } catch {}
      }
      const peer = new window.Peer(this.peerId, { debug: 0 });
      this.peer = peer;

      peer.on('open', () => {
        if (this.destroyed) return;
        this.peerReady = true;
        this._emitStatus();
      });

      peer.on('connection', (conn) => {
        const cid = conn.peer || `p-${randomId()}`;
        this.conns.set(cid, conn);

        conn.on('data', (data) => {
          this._handleIncoming(cid, data);
        });

        conn.on('close', () => {
          this.conns.delete(cid);
          this.clientRoles.delete(cid);
          this.onClientsChange(this.getConnectedRoles());
          this._emitStatus();
        });

        conn.on('error', () => {
          this.conns.delete(cid);
        });
      });

      peer.on('disconnected', () => {
        this.peerReady = false;
        this._emitStatus();
        if (!this.destroyed) {
          clearTimeout(this._reconnectTimer);
          this._reconnectTimer = setTimeout(() => {
            if (!this.destroyed && this.peer && !this.peer.destroyed) {
              try { this.peer.reconnect(); } catch { this._startPeer(); }
            }
          }, CONFIG.net.reconnectDelayMs);
        }
      });

      peer.on('error', (err) => {
        this.peerReady = false;
        this._emitStatus();
        if (!this.destroyed && err?.type !== 'unavailable-id') {
          clearTimeout(this._reconnectTimer);
          this._reconnectTimer = setTimeout(() => this._startPeer(), CONFIG.net.reconnectDelayMs * 2);
        }
      });
    } catch {
      this.peerReady = false;
      this._emitStatus();
    }
  }

  _startMqtt() {
    if (this.destroyed || typeof window.mqtt === 'undefined') {
      return;
    }
    try {
      const client = window.mqtt.connect(CONFIG.net.mqttBrokerUrl, {
        clientId: `doyle-scr-${this.roomCode}-${randomId(4)}`,
        clean: true,
        reconnectPeriod: CONFIG.net.reconnectDelayMs,
      });
      this.mqttClient = client;

      client.on('connect', () => {
        if (this.destroyed) return;
        this.mqttReady = true;
        client.subscribe(this.mqttTopic);
        this._emitStatus();
      });

      client.on('message', (_topic, payload) => {
        try {
          const env = JSON.parse(payload.toString());
          if (!env || env._from === 'screen') return;
          this._handleIncoming(env._from || 'mqtt-remote', env.msg);
        } catch {}
      });

      client.on('offline', () => {
        this.mqttReady = false;
        this._emitStatus();
      });

      client.on('error', () => {
        this.mqttReady = false;
        this._emitStatus();
      });
    } catch {
      this.mqttReady = false;
    }
  }

  _handleIncoming(clientId, msg) {
    if (!msg || typeof msg !== 'object') return;
    if (msg.t === 'hello' && msg.role) {
      this._registerClientRole(clientId, msg.role);
    }
    this.onMessage(msg, clientId);
  }

  broadcast(msg) {
    for (const conn of this.conns.values()) {
      if (conn.open) {
        try { conn.send(msg); } catch {}
      }
    }
    if (this.mqttClient && this.mqttReady) {
      try {
        this.mqttClient.publish(
          this.mqttTopic,
          JSON.stringify({ _from: 'screen', msg }),
          { qos: 0 }
        );
      } catch {}
    }
  }

  destroy() {
    this.destroyed = true;
    clearTimeout(this._reconnectTimer);
    if (this.peer) {
      try { this.peer.destroy(); } catch {}
    }
    if (this.mqttClient) {
      try { this.mqttClient.end(true); } catch {}
    }
  }
}

/**
 * Phone-side remote client: attempts PeerJS first, automatically switches to MQTT
 * if PeerJS cannot establish a connection within 8 seconds, and auto-reconnects every 2s.
 */
export class RemoteClient {
  constructor(roomCode, { onMessage, onStatus } = {}) {
    this.roomCode = roomCode;
    this.targetPeerId = `${CONFIG.net.peerPrefix}${roomCode}`;
    this.mqttTopic = `${CONFIG.net.mqttTopicPrefix}${roomCode}`;
    this.clientId = `rem-${randomId(6)}`;
    this.onMessage = onMessage || (() => {});
    this.onStatus = onStatus || (() => {});

    this.transport = 'none'; // 'peer' | 'mqtt' | 'none'
    this.connected = false;
    this.destroyed = false;
    this.peer = null;
    this.conn = null;
    this.mqttClient = null;
    this.lastHello = null;

    this._fallbackTimer = null;
    this._reconnectTimer = null;
  }

  connect(initialRole = null) {
    if (initialRole) {
      this.lastHello = { t: 'hello', role: initialRole };
    }
    this._setStatus(false, 'connecting');
    this._startPeer();

    // Automatic MQTT fallback if PeerJS does not connect within 8s
    clearTimeout(this._fallbackTimer);
    this._fallbackTimer = setTimeout(() => {
      if (!this.destroyed && !this.connected) {
        this._startMqttFallback();
      }
    }, CONFIG.net.peerFallbackTimeoutMs);
  }

  _setStatus(connected, mode) {
    this.connected = connected;
    this.onStatus({ connected, mode, roomCode: this.roomCode });
  }

  _startPeer() {
    if (this.destroyed || typeof window.Peer === 'undefined') {
      this._startMqttFallback();
      return;
    }

    try {
      if (this.peer) {
        try { this.peer.destroy(); } catch {}
      }
      const peer = new window.Peer(undefined, { debug: 0 });
      this.peer = peer;

      peer.on('open', () => {
        if (this.destroyed) return;
        this._connectPeerChannel();
      });

      peer.on('error', () => {
        if (this.destroyed) return;
        if (this.transport === 'peer') {
          this._setStatus(false, 'reconnecting');
          this._schedulePeerReconnect();
        }
      });

      peer.on('disconnected', () => {
        if (this.destroyed) return;
        if (this.transport === 'peer') {
          this._setStatus(false, 'reconnecting');
          this._schedulePeerReconnect();
        }
      });
    } catch {
      this._startMqttFallback();
    }
  }

  _connectPeerChannel() {
    if (this.destroyed || !this.peer || this.peer.destroyed) return;
    const conn = this.peer.connect(this.targetPeerId, { reliable: true });
    this.conn = conn;

    conn.on('open', () => {
      if (this.destroyed) return;
      clearTimeout(this._fallbackTimer);
      clearTimeout(this._reconnectTimer);
      this.transport = 'peer';
      this._setStatus(true, 'peer');
      if (this.lastHello) {
        this.send(this.lastHello);
      }
    });

    conn.on('data', (data) => {
      this.onMessage(data);
    });

    conn.on('close', () => {
      if (this.destroyed) return;
      if (this.transport === 'peer') {
        this._setStatus(false, 'reconnecting');
        this._schedulePeerReconnect();
      }
    });

    conn.on('error', () => {
      if (this.destroyed) return;
      if (this.transport === 'peer') {
        this._setStatus(false, 'reconnecting');
        this._schedulePeerReconnect();
      }
    });
  }

  _schedulePeerReconnect() {
    clearTimeout(this._reconnectTimer);
    this._reconnectTimer = setTimeout(() => {
      if (this.destroyed || this.connected) return;
      if (this.peer && !this.peer.destroyed && !this.peer.disconnected) {
        this._connectPeerChannel();
      } else {
        this._startPeer();
      }
      // Also kick MQTT fallback if peer stays disconnected
      clearTimeout(this._fallbackTimer);
      this._fallbackTimer = setTimeout(() => {
        if (!this.destroyed && !this.connected) {
          this._startMqttFallback();
        }
      }, CONFIG.net.peerFallbackTimeoutMs);
    }, CONFIG.net.reconnectDelayMs);
  }

  _startMqttFallback() {
    if (this.destroyed || this.mqttClient || typeof window.mqtt === 'undefined') {
      return;
    }
    try {
      const client = window.mqtt.connect(CONFIG.net.mqttBrokerUrl, {
        clientId: `doyle-${this.clientId}`,
        clean: true,
        reconnectPeriod: CONFIG.net.reconnectDelayMs,
      });
      this.mqttClient = client;

      client.on('connect', () => {
        if (this.destroyed) return;
        client.subscribe(this.mqttTopic);
        if (this.transport !== 'peer' || !this.connected) {
          this.transport = 'mqtt';
          this._setStatus(true, 'mqtt');
          if (this.lastHello) {
            this.send(this.lastHello);
          }
        }
      });

      client.on('message', (_topic, payload) => {
        if (this.transport !== 'mqtt') return;
        try {
          const env = JSON.parse(payload.toString());
          if (!env || env._from !== 'screen') return;
          this.onMessage(env.msg);
        } catch {}
      });

      client.on('offline', () => {
        if (this.transport === 'mqtt') {
          this._setStatus(false, 'reconnecting');
        }
      });

      client.on('error', () => {
        if (this.transport === 'mqtt') {
          this._setStatus(false, 'reconnecting');
        }
      });
    } catch {
      this._setStatus(false, 'offline');
    }
  }

  send(msg) {
    if (msg?.t === 'hello') {
      this.lastHello = msg;
    }
    if (this.transport === 'peer' && this.conn && this.conn.open) {
      try {
        this.conn.send(msg);
        return true;
      } catch {
        return false;
      }
    }
    if (this.transport === 'mqtt' && this.mqttClient && this.connected) {
      try {
        this.mqttClient.publish(
          this.mqttTopic,
          JSON.stringify({ _from: this.clientId, msg }),
          { qos: 0 }
        );
        return true;
      } catch {
        return false;
      }
    }
    return false;
  }

  destroy() {
    this.destroyed = true;
    clearTimeout(this._fallbackTimer);
    clearTimeout(this._reconnectTimer);
    if (this.conn) {
      try { this.conn.close(); } catch {}
    }
    if (this.peer) {
      try { this.peer.destroy(); } catch {}
    }
    if (this.mqttClient) {
      try { this.mqttClient.end(true); } catch {}
    }
  }
}
