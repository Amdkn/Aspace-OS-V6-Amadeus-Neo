module.exports = function health(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method !== 'GET' && req.method !== 'HEAD') {
    res.setHeader('Allow', 'GET, HEAD');
    return res.status(405).end();
  }
  if (req.method === 'HEAD') return res.status(200).end();
  const value = process.env.VERCEL_GIT_COMMIT_SHA;
  const revision = /^[a-f0-9]{40}$/.test(value || '') ? value : null;
  return res.status(200).json({ service: 'aspace-v6', revision, scope: 'http-only' });
};
