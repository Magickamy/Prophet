function 创建MuxCool管理器(发送载荷, 打开TCP) {
  const 最大元数据 = 512, 最大缓存 = 2 * 1024 * 1024;
  const 最大会话 = 16, 单会话待写上限 = 1024 * 1024, 总待写上限 = 8 * 1024 * 1024;
  const 会话表 = new Map();
  let 输入缓存 = new Uint8Array(0), 总待写字节 = 0, 已关闭 = false;
  let 发送链 = Promise.resolve();
  const 发送 = (数据) => {
    发送链 = 发送链.then(() => { if (!已关闭) return 发送载荷(数据); });
    发送链.catch(() => { 已关闭 = true; });
    return 发送链;
  };
  const 组帧 = (id, 状态, 数据 = null) => {
    const payload = 数据 ? 数据转Uint8Array(数据) : new Uint8Array(0);
    if (payload.byteLength > 65535) throw new Error("Mux.Cool payload exceeds 65535 bytes");
    const metadata = new Uint8Array([id >>> 8, id & 255, 状态, payload.byteLength ? 1 : 0]);
    const extra = payload.byteLength ? 拼接字节数据(new Uint8Array([payload.byteLength >>> 8, payload.byteLength & 255]), payload) : new Uint8Array(0);
    const frame = new Uint8Array(2 + metadata.byteLength + extra.byteLength);
    frame[0] = 0; frame[1] = metadata.byteLength; frame.set(metadata, 2); frame.set(extra, 2 + metadata.byteLength);
    return frame;
  };
  const 发送数据 = async (id, 数据) => {
    const bytes = 数据转Uint8Array(数据);
    for (let offset = 0; offset < bytes.byteLength; offset += 65535) {
      await 发送(组帧(id, 2, bytes.subarray(offset, Math.min(bytes.byteLength, offset + 65535))));
    }
  };
  const 关闭会话 = async (session, 回送End) => {
    if (!session || session.closed) return;
    session.closed = true;
    if (会话表.get(session.id) === session) 会话表.delete(session.id);
    try { await session.writeChain; } catch (_) {}
    try { session.reader?.cancel?.(); } catch (_) {}
    try { session.writer?.close?.(); } catch (_) {}
    try { session.remote?.close?.(); } catch (_) {}
    try { session.cleanup?.(); } catch (_) {}
    if (回送End && !已关闭) { try { await 发送(组帧(session.id, 3)); } catch (_) {} }
  };
  const 安排写入 = (session, 数据) => {
    const bytes = 数据转Uint8Array(数据);
    if (!bytes.byteLength || session.closed) return;
    if (session.pendingBytes + bytes.byteLength > 单会话待写上限 || 总待写字节 + bytes.byteLength > 总待写上限) {
      void 关闭会话(session, true);
      throw new Error("Mux.Cool pending-write limit exceeded");
    }
    session.pendingBytes += bytes.byteLength; 总待写字节 += bytes.byteLength;
    session.writeChain = session.writeChain.then(async () => {
      await session.ready;
      if (!session.closed) await session.writer.write(bytes);
    }).catch((error) => { void 关闭会话(session, true); throw error; }).finally(() => {
      session.pendingBytes -= bytes.byteLength; 总待写字节 -= bytes.byteLength;
    });
    session.writeChain.catch(() => {});
  };
  const 解码新地址 = (metadata) => {
    if (metadata.byteLength < 8) throw new Error("Mux.Cool New metadata is truncated");
    if (metadata[4] !== 1) throw new Error("Mux.Cool supports TCP sessions only");
    const port = (metadata[5] << 8) | metadata[6], type = metadata[7];
    let cursor = 8, host = "";
    if (!port) throw new Error("Mux.Cool destination port is invalid");
    if (type === 1) {
      if (metadata.byteLength !== cursor + 4) throw new Error("Mux.Cool IPv4 metadata length is invalid");
      host = Array.from(metadata.subarray(cursor, cursor + 4)).join(".");
    } else if (type === 2) {
      if (metadata.byteLength < cursor + 1) throw new Error("Mux.Cool domain metadata is truncated");
      const length = metadata[cursor++];
      if (!length || metadata.byteLength !== cursor + length) throw new Error("Mux.Cool domain length is invalid");
      host = new TextDecoder().decode(metadata.subarray(cursor, cursor + length));
    } else if (type === 3) {
      if (metadata.byteLength !== cursor + 16) throw new Error("Mux.Cool IPv6 metadata length is invalid");
      const parts = [];
      for (let i = 0; i < 8; i++) parts.push(((metadata[cursor + i * 2] << 8) | metadata[cursor + i * 2 + 1]).toString(16));
      host = parts.join(":");
    } else throw new Error("Mux.Cool address type is invalid");
    return { host, port };
  };
  const 创建会话 = (id, metadata, payload) => {
    if (id === 0 || 会话表.has(id)) throw new Error("Mux.Cool session ID is invalid or duplicated");
    if (会话表.size >= 最大会话) throw new Error("Mux.Cool session limit exceeded");
    const target = 解码新地址(metadata);
    const session = { id, ...target, remote: null, cleanup: null, writer: null, reader: null, pendingBytes: 0, writeChain: Promise.resolve(), ready: null, closed: false };
    会话表.set(id, session);
    session.ready = Promise.resolve().then(() => 打开TCP(session.host, session.port)).then((result) => {
      if (session.closed) { try { (result?.socket || result)?.close?.(); } catch (_) {} return; }
      session.remote = result.socket || result; session.cleanup = result.cleanup || null;
      session.writer = session.remote.writable.getWriter(); session.reader = session.remote.readable.getReader();
      void (async () => {
        try {
          while (!session.closed) {
            const item = await session.reader.read();
            if (item.done) break;
            if (item.value?.byteLength) await 发送数据(id, item.value);
          }
          await 关闭会话(session, true);
        } catch (_) { await 关闭会话(session, true); }
      })();
    }).catch((error) => { void 关闭会话(session, true); throw error; });
    session.ready.catch(() => {});
    if (payload?.byteLength) 安排写入(session, payload);
  };
  const 处理帧 = (metadata, payload) => {
    if (metadata.byteLength < 4) throw new Error("Mux.Cool metadata is too short");
    const id = (metadata[0] << 8) | metadata[1], status = metadata[2], opt = metadata[3];
    if (opt & 0xfe) throw new Error("Mux.Cool option bits are unsupported");
    if (status === 1) { 创建会话(id, metadata, payload); return; }
    if (status === 4) return;
    const session = 会话表.get(id);
    if (!session) throw new Error("Mux.Cool references an unknown session");
    if (metadata.byteLength !== 4) throw new Error("Mux.Cool TCP metadata has unexpected fields");
    if (status === 2) { if (payload?.byteLength) 安排写入(session, payload); return; }
    if (status === 3) {
      if (payload?.byteLength) 安排写入(session, payload);
      void session.writeChain.finally(() => 关闭会话(session, false));
      return;
    }
    throw new Error("Mux.Cool status is invalid");
  };
  const feed = (chunk) => {
    if (已关闭) throw new Error("Mux.Cool carrier is closed");
    const incoming = 数据转Uint8Array(chunk);
    if (输入缓存.byteLength + incoming.byteLength > 最大缓存) throw new Error("Mux.Cool input buffer limit exceeded");
    输入缓存 = 输入缓存.byteLength ? 拼接字节数据(输入缓存, incoming) : incoming.slice();
    while (输入缓存.byteLength >= 2) {
      const metadataLength = (输入缓存[0] << 8) | 输入缓存[1];
      if (metadataLength < 4 || metadataLength > 最大元数据) throw new Error("Mux.Cool metadata length is invalid");
      if (输入缓存.byteLength < 2 + metadataLength) break;
      const metadata = 输入缓存.subarray(2, 2 + metadataLength), opt = metadata[3];
      let frameLength = 2 + metadataLength, payload = null;
      if (opt & 1) {
        if (输入缓存.byteLength < frameLength + 2) break;
        const payloadLength = (输入缓存[frameLength] << 8) | 输入缓存[frameLength + 1];
        frameLength += 2;
        if (输入缓存.byteLength < frameLength + payloadLength) break;
        payload = 输入缓存.subarray(frameLength, frameLength + payloadLength);
        frameLength += payloadLength;
      }
      处理帧(metadata, payload);
      输入缓存 = 输入缓存.slice(frameLength);
    }
  };
  const close = async () => {
    if (已关闭) return;
    已关闭 = true;
    const current = Array.from(会话表.values());
    await Promise.all(current.map((session) => 关闭会话(session, false)));
    会话表.clear(); 输入缓存 = new Uint8Array(0);
  };
  return { feed, close, stats: () => ({ sessions: 会话表.size, pendingBytes: 总待写字节 }) };
}