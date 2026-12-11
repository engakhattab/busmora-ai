import http from 'k6/http';
import { check } from 'k6';

export const options = {
  vus: 10,
  duration: '30s',
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
  },
};

export default function () {
  const response = http.get('http://127.0.0.1:8100/health/ready');
  check(response, {
    'readiness returns 200': (result) => result.status === 200,
    'readiness reports ready': (result) => result.json('status') === 'ready',
  });
}
