import http from 'k6/http';
import { check } from 'k6';

export const options = {
  vus: 1,
  iterations: 1,
  thresholds: { checks: ['rate==1'] },
};

export default function () {
  const base = __ENV.BASE_URL;
  if (!base || __ENV.TARGET_CONFIRMED !== 'isolated-approved') {
    throw new Error('Explicit approved target required');
  }
  for (const path of ['/health/live', '/health/ready', '/profile']) {
    const expected = path === '/profile' ? 401 : 200;
    const response = http.get(`${base}${path}`, {
      redirects: 0,
      timeout: '10s',
      tags: { name: path },
      responseCallback: http.expectedStatuses(expected),
    });
    check(response, {
      [`${path} expected status`]: (r) => r.status === expected,
      [`${path} JSON response`]: (r) => {
        try { return r.json() !== null; } catch (_) { return false; }
      },
    });
  }
}
