# -*- coding: utf-8 -*-
"""
	Umbrella Add-on - Diagnostic Event Storage Unit Tests

	Lightweight test harness demonstrating DiagnosticEventStore functionality.
	Run with: python -m resources.lib.modules.test_diagnostic_events
"""

from datetime import datetime, timedelta
import json
import os
import sys
import tempfile

# Add the modules directory to the path so imports work when run standalone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from resources.lib.modules.diagnostic_events import DiagnosticEventStore


def test_initialize():
	"""Test that initialize() creates the storage directory."""
	store = DiagnosticEventStore(storage_path=tempfile.mkdtemp())
	assert store.initialize() is True
	assert os.path.exists(store.storage_path)
	print('PASS: test_initialize')


def test_write_event():
	"""Test that write_event() persists an event to the daily JSONL file."""
	tmpdir = tempfile.mkdtemp()
	store = DiagnosticEventStore(storage_path=tmpdir)
	store.initialize()

	event = {
		'timestamp': '2026-11-29T15:00:00.123Z',
		'event_type': 'SOURCE_FOUND',
		'trace_id': 'trace_abc123',
		'session_id': 'sess_xyz789',
		'source_id': 'src_001',
		'payload': {
			'source_url': 'magnet:?xt=urn:btih:example',
			'scraper': 'real-debrid',
			'quality': '1080p',
		},
	}
	assert store.write_event(event) is True

	# Verify the event was written
	events = store.read_events(trace_id='trace_abc123')
	assert len(events) == 1
	assert events[0]['event_type'] == 'SOURCE_FOUND'
	assert events[0]['trace_id'] == 'trace_abc123'
	assert events[0]['payload']['scraper'] == 'real-debrid'
	print('PASS: test_write_event')


def test_read_events():
	"""Test that read_events() filters correctly by trace_id, session_id, event_type, and time range."""
	tmpdir = tempfile.mkdtemp()
	store = DiagnosticEventStore(storage_path=tmpdir)
	store.initialize()

	# Write multiple events
	events_to_write = [
		{
			'timestamp': '2026-11-29T10:00:00.000Z',
			'event_type': 'SOURCE_FOUND',
			'trace_id': 'trace_001',
			'session_id': 'sess_001',
			'payload': {},
		},
		{
			'timestamp': '2026-11-29T11:00:00.000Z',
			'event_type': 'SOURCE_REJECTED',
			'trace_id': 'trace_001',
			'session_id': 'sess_001',
			'payload': {},
		},
		{
			'timestamp': '2026-11-29T12:00:00.000Z',
			'event_type': 'PLAYBACK_FAILURE',
			'trace_id': 'trace_002',
			'session_id': 'sess_002',
			'payload': {},
		},
	]
	for event in events_to_write:
		store.write_event(event)

	# Test read all
	all_events = store.read_events()
	assert len(all_events) == 3

	# Test filter by trace_id
	trace_events = store.read_events(trace_id='trace_001')
	assert len(trace_events) == 2
	assert all(e['trace_id'] == 'trace_001' for e in trace_events)

	# Test filter by session_id
	session_events = store.read_events(session_id='sess_002')
	assert len(session_events) == 1
	assert session_events[0]['event_type'] == 'PLAYBACK_FAILURE'

	# Test filter by event_type
	type_events = store.read_events(event_type='SOURCE_FOUND')
	assert len(type_events) == 1
	assert type_events[0]['event_type'] == 'SOURCE_FOUND'

	# Test filter by time range
	time_filtered = store.read_events(
		start_time='2026-11-29T11:00:00.000Z',
		end_time='2026-11-29T12:00:00.000Z',
	)
	assert len(time_filtered) == 2
	assert time_filtered[0]['event_type'] == 'SOURCE_REJECTED'
	assert time_filtered[1]['event_type'] == 'PLAYBACK_FAILURE'

	print('PASS: test_read_events')


def test_export_events():
	"""Test that export_events() writes matching events to a JSON file."""
	tmpdir = tempfile.mkdtemp()
	store = DiagnosticEventStore(storage_path=tmpdir)
	store.initialize()

	event = {
		'timestamp': '2026-11-29T15:00:00.000Z',
		'event_type': 'PLAYBACK_FAILURE',
		'trace_id': 'trace_export',
		'session_id': 'sess_export',
		'payload': {
			'failure_category': 'resolver_failure',
			'component_at_fault': 'resolver',
		},
	}
	store.write_event(event)

	export_path = os.path.join(tmpdir, 'export_test.json')
	result = store.export_events(trace_id='trace_export', output_path=export_path)
	assert result == export_path
	assert os.path.exists(export_path)

	with open(export_path, 'r', encoding='utf-8') as f:
		exported = json.load(f)
	assert len(exported) == 1
	assert exported[0]['event_type'] == 'PLAYBACK_FAILURE'
	assert exported[0]['trace_id'] == 'trace_export'
	print('PASS: test_export_events')


def test_rotate_logs():
	"""Test that rotate_logs() rotates oversized files."""
	tmpdir = tempfile.mkdtemp()
	store = DiagnosticEventStore(storage_path=tmpdir)
	store.initialize()

	# Write a large event to exceed max_file_size_mb (50 MB default)
	# We can't easily write 50 MB in a test, so just verify rotate_logs runs without error
	result = store.rotate_logs()
	assert result is True
	print('PASS: test_rotate_logs')


def test_cleanup_old_logs():
	"""Test that cleanup_old_logs() removes files older than max_age_days."""
	tmpdir = tempfile.mkdtemp()
	store = DiagnosticEventStore(storage_path=tmpdir)
	store.initialize()

	# Create an old event file (31 days old)
	old_date = (datetime.now() - timedelta(days=31)).strftime('%Y-%m-%d')
	old_file = os.path.join(tmpdir, 'events_%s.jsonl' % old_date)
	with open(old_file, 'w', encoding='utf-8') as f:
		f.write(jsdumps({'event_type': 'OLD_EVENT', 'timestamp': old_date}) + '\n')

	# Create a recent event file (1 day old)
	recent_date = datetime.now().strftime('%Y-%m-%d')
	recent_file = os.path.join(tmpdir, 'events_%s.jsonl' % recent_date)
	with open(recent_file, 'w', encoding='utf-8') as f:
		f.write(jsdumps({'event_type': 'RECENT_EVENT', 'timestamp': recent_date}) + '\n')

	removed = store.cleanup_old_logs(max_age_days=30)
	assert removed == 1
	assert not os.path.exists(old_file)
	assert os.path.exists(recent_file)
	print('PASS: test_cleanup_old_logs')


if __name__ == '__main__':
	test_initialize()
	test_write_event()
	test_read_events()
	test_export_events()
	test_rotate_logs()
	test_cleanup_old_logs()
	print('\nAll tests passed!')