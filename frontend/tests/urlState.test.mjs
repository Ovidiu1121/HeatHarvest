import assert from 'node:assert/strict'
import test from 'node:test'
import { readUrlState, writeUrlState } from '../src/urlState.ts'

test('the plain address is the Explore page with no facility', () => {
    assert.deepEqual(readUrlState(''), { page: 'Explore', facilityId: '' })
    assert.equal(writeUrlState({ page: 'Explore', facilityId: '' }), '')
})

test('writes the page and the facility and reads them back', () => {
    for (const state of [
        { page: 'Explore', facilityId: 'plo_003' },
        { page: 'Opportunity Analysis', facilityId: 'plo_001' },
        { page: 'Compare & Audit', facilityId: '' },
    ]) {
        assert.deepEqual(readUrlState(writeUrlState(state)), state)
    }
    assert.equal(writeUrlState({ page: 'Opportunity Analysis', facilityId: 'plo_001' }), '?page=analysis&facility=plo_001')
    assert.equal(writeUrlState({ page: 'Explore', facilityId: 'plo_003' }), '?facility=plo_003')
})

test('ignores unknown pages and unsafe facility ids', () => {
    assert.deepEqual(readUrlState('?page=admin&facility=../etc'), { page: 'Explore', facilityId: '' })
    assert.deepEqual(readUrlState('?page=compare&facility=' + 'x'.repeat(200)), { page: 'Compare & Audit', facilityId: '' })
    assert.deepEqual(readUrlState('?facility=<script>'), { page: 'Explore', facilityId: '' })
})
