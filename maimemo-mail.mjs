#!/usr/bin/env node
/**
 * 墨墨每日阅读 · 邮件推送
 * 复用 Szu 备考仓库的 SMTP 引擎（Node 原生 TLS + AUTH LOGIN）。
 * 从 maimemo-articles/ 读取当天文章，作为纯文本正文发送。
 *
 * 环境变量：
 *  MAIL_FROM, MAIL_AUTH   必填（发件邮箱 + 授权码）
 *  MAIL_TO               选填，默认同 MAIL_FROM
 *  MAIL_SMTP, MAIL_PORT  选填，默认按邮箱域名推断 / 465
 *  ARTICLE_DATE          选填，默认今天（北京时间），格式 YYYY-MM-DD
 *  ARTICLE_DIR           选填，默认 maimemo-articles
 *  SZU_NOTIFY_DRY=1      选填，只生成不发送（测试用）
 */
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import net from 'node:net';
import tls from 'node:tls';

const ENV = process.env;
const MAIL_FROM = (ENV.MAIL_FROM || '').trim();
const MAIL_AUTH = (ENV.MAIL_AUTH || '').replace(/[\s\u200b-\u200d\ufeff]/g, '');
const MAIL_TO = (ENV.MAIL_TO || '').trim() || MAIL_FROM;
const MAIL_DOMAIN = (MAIL_FROM.split('@')[1] || '').toLowerCase();
const SMTP_BY_DOMAIN = {
  'qq.com': 'smtp.qq.com', 'foxmail.com': 'smtp.qq.com', 'vip.qq.com': 'smtp.qq.com',
  '163.com': 'smtp.163.com', '126.com': 'smtp.126.com', 'yeah.net': 'smtp.yeah.net',
  'sina.com': 'smtp.sina.com', 'sina.cn': 'smtp.sina.cn', 'sohu.com': 'smtp.sohu.com',
  '139.com': 'smtp.139.com', '189.cn': 'smtp.189.cn', 'aliyun.com': 'smtp.aliyun.com',
  'gmail.com': 'smtp.gmail.com', 'outlook.com': 'smtp-mail.outlook.com',
  'hotmail.com': 'smtp-mail.outlook.com'
};
const MAIL_SMTP = (ENV.MAIL_SMTP || '').trim() || SMTP_BY_DOMAIN[MAIL_DOMAIN] || (MAIL_DOMAIN ? 'smtp.' + MAIL_DOMAIN : 'smtp.qq.com');
const MAIL_PORT = (ENV.MAIL_PORT || '').trim() || '465';
const DRY = ENV.SZU_NOTIFY_DRY === '1';
const BJ = 8 * 3600 * 1000;
const pad = n => String(n).padStart(2, '0');
const now = new Date(Date.now() + BJ);
const TODAY = ENV.ARTICLE_DATE || (now.getUTCFullYear() + '-' + pad(now.getUTCMonth() + 1) + '-' + pad(now.getUTCDate()));
const WEEKDAY = '日一二三四五六'[now.getUTCDay()];
const ARTICLE_DIR = ENV.ARTICLE_DIR || 'maimemo-articles';
const GIST_ID = (ENV.GIST_ID || '').trim();
const GIST_TOKEN = (ENV.GIST_TOKEN || '').trim();

// 去重：每天只发一封墨墨文章邮件，状态存进现有 szu-mail-log.json
async function mailLog() {
  if (!GIST_ID || !GIST_TOKEN) return null;
  try {
    const res = await fetch('https://api.github.com/gists/' + encodeURIComponent(GIST_ID), {
      headers: { 'Authorization': 'Bearer ' + GIST_TOKEN, 'Accept': 'application/vnd.github+json', 'User-Agent': 'memo-mail' }
    });
    if (!res.ok) return null;
    const g = await res.json();
    const f = g.files && g.files['szu-mail-log.json'];
    if (!f) return null;
    let txt = typeof f.content === 'string' ? f.content : '';
    if (!txt && f.raw_url) txt = await (await fetch(f.raw_url)).text();
    return txt ? JSON.parse(txt) : null;
  } catch (e) { return null; }
}
async function markSent(log) {
  if (!GIST_ID || !GIST_TOKEN) return;
  try {
    const next = Object.assign({}, log || {}, { ['memo_' + TODAY]: true });
    await fetch('https://api.github.com/gists/' + encodeURIComponent(GIST_ID), {
      method: 'PATCH',
      headers: { 'Authorization': 'Bearer ' + GIST_TOKEN, 'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json', 'User-Agent': 'memo-mail' },
      body: JSON.stringify({ files: { 'szu-mail-log.json': { content: JSON.stringify(next, null, 2) } } })
    });
  } catch (e) { console.warn('记录发信状态失败：' + e.message); }
}

function encodeSubject(s) {
  // RFC 2047：按 UTF-8 字符边界切成 ≤39 字节的片段（编码后每行不超过 78 字符），避免超长行被当成乱码
  const parts = [];
  let buf = '';
  for (const ch of String(s)) {
    if (Buffer.byteLength(buf + ch) > 39) { if (buf) parts.push(buf); buf = ch; }
    else buf += ch;
  }
  if (buf) parts.push(buf);
  return parts.map(w => '=?UTF-8?B?' + Buffer.from(w, 'utf8').toString('base64') + '?=').join('\r\n ');
}

function openConn(host, port, timeoutMs) {
  return new Promise((resolve, reject) => {
    const isTls = Number(port) === 465;
    const base = { host, port: Number(port) };
    if (!net.isIP(host)) base.servername = host; // IP 不能作为 SNI，给了 Node 会警告
    const sock = isTls
      ? tls.connect(Object.assign({}, base, process.env.SZU_SMTP_INSECURE === '1' ? { rejectUnauthorized: false } : {}))
      : net.connect(base);
    let settled = false;
    const finish = err => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (err) {
        sock.destroy();
        reject(err);
      } else {
        sock.removeListener('error', onError);
        resolve(sock);
      }
    };
    const onError = err => {
      const e = new Error('连接 ' + host + ':' + port + ' 失败：' + (err.code || err.message));
      e.code = err.code;
      finish(e);
    };
    const timer = setTimeout(() => finish(new Error('连接 ' + host + ':' + port + ' 超时（' + Math.round(timeoutMs / 1000) + ' 秒）')), timeoutMs);
    sock.once('error', onError);
    sock.once(isTls ? 'secureConnect' : 'connect', () => finish(null));
  });
}

// 行缓冲读取 SMTP 应答：多行 250- 以「250 」结尾；STARTTLS 后可以 detach 再 attach 到新 socket
function makeReader(sock, timeoutMs) {
  let buf = '';
  let current = null;
  let failure = null;
  const queued = [];
  const waiters = [];

  function onData(chunk) {
    buf += chunk.toString('utf8');
    let i;
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).replace(/\r$/, '');
      buf = buf.slice(i + 1);
      const w = waiters.shift();
      if (w) { clearTimeout(w.timer); w.resolve(line); }
      else queued.push(line);
    }
  }
  function fail(err) {
    if (!failure) failure = err;
    while (waiters.length) {
      const w = waiters.shift();
      clearTimeout(w.timer);
      w.reject(failure);
    }
  }
  const onError = err => fail(err instanceof Error ? err : new Error(String(err)));
  const onClose = () => fail(new Error('连接被服务器关闭'));

  const api = {
    attach(s) {
      current = s;
      buf = '';
      failure = null;
      s.on('data', onData);
      s.on('error', onError);
      s.on('close', onClose);
    },
    detach() {
      if (!current) return;
      current.removeListener('data', onData);
      current.removeListener('error', onError);
      current.removeListener('close', onClose);
      current = null;
    },
    next() {
      if (queued.length) return Promise.resolve(queued.shift());
      if (failure) return Promise.reject(failure);
      return new Promise((resolve, reject) => {
        const w = { resolve, reject, timer: null };
        w.timer = setTimeout(() => {
          const i = waiters.indexOf(w);
          if (i >= 0) waiters.splice(i, 1);
          reject(new Error('等待服务器响应超时（' + Math.round(timeoutMs / 1000) + ' 秒）'));
        }, timeoutMs);
        waiters.push(w);
      });
    }
  };
  api.attach(sock);
  return api;
}

// 标准 SMTP：465 隐式 TLS，其他端口 EHLO 后 STARTTLS；登录用 AUTH LOGIN（curl 默认的 AUTH PLAIN 会被 QQ 拒绝）
async function smtpSend({ host, port, user, pass, from, rcpts, message, timeout = 20000 }) {
  const transcript = [];
  let sock = null;
  try {
    sock = await openConn(host, port, timeout);
    let reader = makeReader(sock, timeout);

    async function read(stage) {
      const parts = [];
      let code = 0;
      for (let n = 0; n < 60; n++) {
        const line = await reader.next();
        transcript.push('< ' + line);
        const m = /^(\d{3})([ -]?)(.*)$/.exec(line);
        if (!m) { if (line) parts.push(line.trim()); continue; }
        code = Number(m[1]);
        if (m[3]) parts.push(m[3].trim());
        if (m[2] !== '-') break; // "250-" 是多行应答的中间行，其余（含裸 "250"）都算结束
      }
      return { code, text: parts.join(' | ').trim(), stage };
    }
    async function cmd(line, stage, want, mask) {
      transcript.push('> ' + (mask ? '<' + mask + ' 已隐藏>' : line));
      sock.write(line + '\r\n');
      const r = await read(stage);
      if (!want.includes(r.code)) {
        throw Object.assign(
          new Error(stage + ' 失败（服务器返回 ' + (r.code || '无标准应答') + '）：' + (r.text || '（无文本）')),
          { code: r.code, stage }
        );
      }
      return r;
    }

    const greet = await read('连接');
    if (greet.code !== 220) {
      throw Object.assign(
        new Error('连接被拒绝（' + (greet.code || '无标准应答') + '）：' + (greet.text || '（无文本）')),
        { code: greet.code, stage: '连接' }
      );
    }

    const ehloName = (from.split('@')[1] || 'szu-notify').replace(/[^a-zA-Z0-9.-]/g, '') || 'szu-notify';
    await cmd('EHLO ' + ehloName, 'EHLO', [250]);

    if (Number(port) !== 465) {
      await cmd('STARTTLS', 'STARTTLS', [220]);
      reader.detach();
      const plain = sock;
      const secure = await new Promise((resolve, reject) => {
        const opts = { socket: plain };
        if (!net.isIP(host)) opts.servername = host;
        if (process.env.SZU_SMTP_INSECURE === '1') opts.rejectUnauthorized = false;
        const t = tls.connect(opts, () => resolve(t));
        t.once('error', err => {
          const e = new Error('STARTTLS 握手失败：' + (err.code || err.message));
          e.code = err.code;
          reject(e);
        });
      });
      sock = secure;
      reader = makeReader(secure, timeout);
      await cmd('EHLO ' + ehloName, 'EHLO(STARTTLS)', [250]);
    }

    await cmd('AUTH LOGIN', 'AUTH LOGIN', [334]);
    await cmd(Buffer.from(user, 'utf8').toString('base64'), 'AUTH 账号', [334], '账号');
    await cmd(Buffer.from(pass, 'utf8').toString('base64'), 'AUTH 授权码', [235], '授权码');

    await cmd('MAIL FROM:<' + from + '>', 'MAIL FROM', [250]);
    for (const rcpt of rcpts) await cmd('RCPT TO:<' + rcpt + '>', 'RCPT TO ' + rcpt, [250, 251]);
    await cmd('DATA', 'DATA', [354]);

    const stuffed = message.replace(/^\./gm, '..');
    transcript.push('> [正文 ' + Buffer.byteLength(message) + ' 字节]');
    sock.write(stuffed + (stuffed.endsWith('\r\n') ? '' : '\r\n') + '.\r\n');
    const bodyRes = await read('正文');
    if (bodyRes.code !== 250) {
      throw Object.assign(
        new Error('正文被拒（服务器返回 ' + (bodyRes.code || '无标准应答') + '）：' + (bodyRes.text || '（无文本）')),
        { code: bodyRes.code, stage: '正文' }
      );
    }

    try {
      transcript.push('> QUIT');
      sock.write('QUIT\r\n');
      await read('QUIT');
    } catch (e) { /* 信已收下，QUIT 异常不影响结果 */ }

    console.log('SMTP 对话（凭据已隐藏）：');
    transcript.forEach(line => console.log('  ' + line));
  } catch (e) {
    e.transcript = transcript;
    throw e;
  } finally {
    if (sock) { try { sock.destroy(); } catch (e) {} }
  }
}

async function sendMail(subject, body) {
  const subj = encodeSubject(subject);
  const b64 = Buffer.from(body, 'utf8').toString('base64').replace(/(.{76})/g, '$1\r\n');
  const dom = (MAIL_FROM.split('@')[1] || 'localhost').replace(/[^a-zA-Z0-9.-]/g, '') || 'localhost';
  const msgId = '<szu-notify-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8) + '@' + dom + '>';
  const rcpts = MAIL_TO.split(/[,;，；\s]+/).map(s => s.trim()).filter(Boolean);
  if (!rcpts.length) throw new Error('MAIL_TO 为空，无法确定收件人');
  const eml = [
    'From: ' + MAIL_FROM,
    'To: ' + rcpts.join(', '),
    'Subject: ' + subj,
    'Message-ID: ' + msgId,
    'MIME-Version: 1.0',
    'Content-Type: text/plain; charset=UTF-8',
    'Content-Transfer-Encoding: base64',
    'Date: ' + new Date().toUTCString(),
    '',
    b64,
    ''
  ].join('\r\n');
  const file = '/tmp/szu-mail.eml';
  writeFileSync(file, eml);
  if (DRY) {
    console.log('[dry] 邮件已生成：' + file);
    console.log('[dry] SMTP：' + MAIL_SMTP + ':' + MAIL_PORT + '，账号 ' + MAIL_FROM
      + '，授权码长度 ' + MAIL_AUTH.length);
    console.log(eml.split('\r\n').slice(0, 9).join('\n'));
    return;
  }
  const port = Number(MAIL_PORT) || 465;
  const HINTS = {
    530: '服务器要求先认证：确认该邮箱已开启 SMTP 服务，MAIL_AUTH 填授权码而不是登录密码。',
    534: '服务器要求更安全的登录方式：请使用邮箱的授权码 / 应用专用密码。',
    504: '服务器不支持 AUTH LOGIN：可把 MAIL_PORT 设为 587 再试，或换 QQ / 163 邮箱。',
    535: '账号或授权码不对，或该邮箱没有开启 SMTP 服务。'
      + 'QQ 邮箱：设置 → 账号 → 开启「POP3/SMTP 服务」后生成授权码（16 位），不要填登录密码。'
      + '如果确认授权码无误，可能是短时间内尝试过多被临时限制，等 10～30 分钟再试。',
    550: '发件地址被拒绝：确认 MAIL_FROM 就是该邮箱本身，且账号状态正常。',
    553: '发件地址格式不对：MAIL_FROM 要填完整邮箱，如 xxx@qq.com。',
    554: '服务器拒收了这封信（多为频率或内容风控），稍后再试。',
    421: '服务器太忙或连接被限流，稍后再试。'
  };
  try {
    console.log('SMTP：' + MAIL_SMTP + ':' + port + '，' + (port === 465 ? '隐式 TLS' : 'STARTTLS') + '，AUTH LOGIN');
    await smtpSend({ host: MAIL_SMTP, port, user: MAIL_FROM, pass: MAIL_AUTH, from: MAIL_FROM, rcpts, message: eml });
  } catch (e) {
    const code = e.code;
    const numeric = typeof code === 'number' ? code : 0;
    let hint = HINTS[numeric] || '';
    const text = String(e.message || '') + ' ' + String(code || '');
    if (!hint) {
      if (String(code) === 'ENOTFOUND' || String(code) === 'EAI_AGAIN') hint = '域名解析失败：检查 MAIL_SMTP（' + MAIL_SMTP + '）或网络。';
      else if (String(code) === 'ECONNREFUSED') hint = '服务器拒绝连接：' + MAIL_SMTP + ':' + port + ' 可能不开放这个端口，可把 MAIL_PORT 设为 587 再试。';
      else if (/CERT|altname|self.signed|证书/i.test(text)) hint = '服务器证书校验失败：网络可能被代理拦截，换网络（如手机热点）再试。';
      else if (/TLS|SSL/i.test(text)) hint = 'TLS 握手失败：可把 MAIL_PORT 设为 587 再试。';
      else if (/超时/.test(String(e.message))) hint = '网络超时：' + MAIL_SMTP + ':' + port + ' 连不通，可换网络或端口（587）再试。';
    }
    const lines = e.transcript || [];
    throw new Error(String(e.message || e)
      + (lines.length ? '\n对话（已隐藏登录凭据）：\n' + lines.join('\n') : '')
      + (hint ? '\n提示：' + hint : '')
      + '\n配置：' + MAIL_FROM + ' → ' + rcpts.join(', ') + ' @ ' + MAIL_SMTP + ':' + port
      + '，授权码长度 ' + MAIL_AUTH.length);
  }
  console.log('邮件已发送 → ' + rcpts.join(', ') + '（' + MAIL_SMTP + ':' + port + '）');
  console.log('主题：' + subject);
}


(async () => {
  if (!MAIL_FROM || !MAIL_AUTH) {
    console.error('未配置 MAIL_FROM / MAIL_AUTH，邮件无法发送。');
    process.exit(1);
  }
  const file = ARTICLE_DIR + '/' + TODAY + '.md';
  if (!existsSync(file)) {
    console.error('找不到当天文章：' + file);
    process.exit(1);
  }
  const md = readFileSync(file, 'utf8');
  const body = md
    .replace(/^#+\s*/gm, '')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/^\|.*\|$/gm, '')
    .replace(/^---+$/gm, '')
    .replace(/<details>[\s\S]*?<\/details>/g, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
  const subject = '墨墨每日阅读 · ' + TODAY + ' 周' + WEEKDAY;
  const log = await mailLog();
  if (log && log['memo_' + TODAY] && ENV.FORCE_MAIL !== '1') {
    console.log('今天的墨墨文章邮件已发过，跳过（FORCE_MAIL=1 可强制补发）');
    return;
  }
  console.log('文章：' + file + '（' + md.length + ' 字）');
  await sendMail(subject, body);
  await markSent(log);
})().catch(err => {
  console.error('推送失败：' + (err && err.message ? err.message : err));
  process.exit(1);
});
