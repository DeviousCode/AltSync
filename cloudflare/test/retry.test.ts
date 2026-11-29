import {test} from 'node:test';
import assert from 'node:assert/strict';
import {retryDelay} from '../src/retry';
test('transient failures do not grow to multi-minute restoration delays',()=>{
  assert.equal(retryDelay(503),30);
  assert.equal(retryDelay(undefined),30);
  assert.equal(retryDelay(429,75.5),76);
  assert.equal(retryDelay(403),300);
});
