// Telos Study sync relay (telos/sync.py): one end-to-end-encrypted blob per space in Workers KV. The server never sees
// a key or plaintext. A space's first PUT records SHA-256(auth token); every later GET or PUT must present that token.
// GET /space/<32 hex>  -> 200 blob + ETag "<version>" | 404
// PUT /space/<32 hex>  (If-Match: "<version>" or If-None-Match: *) -> 204 + ETag | 412 on a version mismatch
// KV is eventually consistent, so If-Match is a best-effort guard (fine for one person's few devices).
const MAX = 10 * 1024 * 1024
const enc = new TextEncoder()
const err = (status, detail) => Response.json({ detail }, { status })

async function sha256hex(text) {
  const d = new Uint8Array(await crypto.subtle.digest('SHA-256', enc.encode(text)))
  return [...d].map((b) => b.toString(16).padStart(2, '0')).join('')
}

export default {
  async fetch(req, env) {
    const id = new URL(req.url).pathname.match(/^\/space\/([0-9a-f]{32})$/)?.[1]
    if (!id) return err(404, 'not found')
    if (req.method !== 'GET' && req.method !== 'PUT') return err(405, 'method not allowed')
    const token = (req.headers.get('Authorization') || '').match(/^Bearer ([0-9a-f]{64})$/)?.[1]
    if (!token) return err(401, 'bad token')
    const auth = await sha256hex(token)
    const { value, metadata } = await env.SPACES.getWithMetadata(id, 'arrayBuffer')
    if (metadata && !crypto.subtle.timingSafeEqual(enc.encode(auth), enc.encode(metadata.auth))) return err(401, 'bad token')
    const ver = metadata ? `"${metadata.ver}"` : null

    if (req.method === 'GET') {
      if (!metadata) return err(404, 'no such space')
      return new Response(value, { headers: { ETag: ver, 'Content-Type': 'application/octet-stream', 'Cache-Control': 'no-store' } })
    }
    const ifMatch = req.headers.get('If-Match')?.replace(/^W\//, '')
    if ((ifMatch != null && ifMatch !== ver) || (req.headers.get('If-None-Match') === '*' && metadata)) return err(412, 'version mismatch')
    if (Number(req.headers.get('Content-Length') || 0) > MAX) return err(413, 'too large')
    const body = await req.arrayBuffer()
    if (body.byteLength > MAX) return err(413, 'too large')
    if (!body.byteLength) return err(400, 'empty body')
    const next = (metadata?.ver ?? 0) + 1
    await env.SPACES.put(id, body, { metadata: { auth, ver: next } })
    return new Response(null, { status: 204, headers: { ETag: `"${next}"` } })
  },
}
