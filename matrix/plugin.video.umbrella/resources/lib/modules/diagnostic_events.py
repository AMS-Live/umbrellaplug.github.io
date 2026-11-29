# -*- coding: utf-8 -*-
"""
	Umbrella Add-on - Diagnostic Event Storage
"""

from datetime import datetime, timedelta
from json import dumps as jsdumps, loads as jsloads
import os
import re
from resources.lib.modules import control
from resources.lib.modules import log_utils

LOGPATH = control.transPath(joinPath := __import__('os').path.join(control.dataPath, 'diagnostic_events'))


class DiagnosticEventStore:
	"""Persistent diagnostic event storage for the Kodi ecosystem.

	Stores diagnostic events as JSON Lines (one JSON object per line) in
	special://profile/diagnostic_events/. Provides rotation, retention,
	and export capabilities.
	"""

	def __init__(self, storage_path=None):
		if storage_path is None:
			storage_path = control.transPath(joinPath := __import__('os').path.join(control.dataPath, 'diagnostic_events'))
		self.storage_path = storage_path
		self.max_files = 30
		self.max_age_days = 30
		self.max_file_size_mb = 50

	def initialize(self):
		"""Create the diagnostic events storage directory if missing."""
		try:
			if not control.existsPath(self.storage_path):
				control.makeDirs(self.storage_path)
			return True
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
			return False

	def write_event(self, event):
		"""Write a single diagnostic event to the daily JSONL file.

		Args:
			event (dict): Event dictionary with at least 'event_type' and 'timestamp'.

		Returns:
			bool: True if written successfully, False otherwise.
		"""
		try:
			self.initialize()
			today = datetime.now().strftime('%Y-%m-%d')
			file_path = control.joinPath(self.storage_path, 'events_%s.jsonl' % today)
			event_line = jsdumps(event, ensure_ascii=False)
			with open(file_path, 'a', encoding='utf-8') as f:
				f.write(event_line + '\n')
			return True
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
			return False

	def read_events(self, trace_id=None, session_id=None, event_type=None,
					start_time=None, end_time=None):
		"""Read diagnostic events matching the given filters.

		Args:
			trace_id (str): Filter by trace ID.
			session_id (str): Filter by session ID.
			event_type (str): Filter by event type.
			start_time (str): ISO 8601 start time (inclusive).
			end_time (str): ISO 8601 end time (inclusive).

		Returns:
			list[dict]: List of matching event dictionaries.
		"""
		events = []
		try:
			self.initialize()
			if not control.existsPath(self.storage_path):
				return events
			files = control.listDir(self.storage_path)[1]
			for file_name in sorted(files):
				if not file_name.endswith('.jsonl'):
					continue
				file_path = control.joinPath(self.storage_path, file_name)
				with open(file_path, 'r', encoding='utf-8') as f:
					for line in f:
						line = line.strip()
						if not line:
							continue
						try:
							event = jsloads(line)
						except Exception:
							continue
						if trace_id and event.get('trace_id') != trace_id:
							continue
						if session_id and event.get('session_id') != session_id:
							continue
						if event_type and event.get('event_type') != event_type:
							continue
						if start_time and event.get('timestamp', '') < start_time:
							continue
						if end_time and event.get('timestamp', '') > end_time:
							continue
						events.append(event)
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
		return events

	def export_events(self, trace_id=None, session_id=None, event_type=None,
					  start_time=None, end_time=None, output_path=None):
		"""Export matching events to a JSON file.

		Args:
			trace_id (str): Filter by trace ID.
			session_id (str): Filter by session ID.
			event_type (str): Filter by event type.
			start_time (str): ISO 8601 start time (inclusive).
			end_time (str): ISO 8601 end time (inclusive).
			output_path (str): Output file path. Defaults to
				special://profile/diagnostic_events_export.json.

		Returns:
			str: Path to the exported file, or None on failure.
		"""
		try:
			events = self.read_events(
				trace_id=trace_id,
				session_id=session_id,
				event_type=event_type,
				start_time=start_time,
				end_time=end_time,
			)
			if output_path is None:
				output_path = control.transPath(
					joinPath := __import__('os').path.join(control.dataPath, 'diagnostic_events_export.json')
				)
			with open(output_path, 'w', encoding='utf-8') as f:
				jsdumps(events, f, ensure_ascii=False, indent=2)
			return output_path
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
			return None

	def rotate_logs(self):
		"""Rotate the current day's log file if it exceeds max_file_size_mb."""
		try:
			self.initialize()
			if not control.existsPath(self.storage_path):
				return False
			files = control.listDir(self.storage_path)[1]
			for file_name in files:
				if not file_name.endswith('.jsonl'):
					continue
				file_path = control.joinPath(self.storage_path, file_name)
				try:
					size_mb = os.path.getsize(file_path) / (1024 * 1024)
				except Exception:
					continue
				if size_mb > self.max_file_size_mb:
					timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
					rotated_path = control.joinPath(
						self.storage_path, file_name.replace('.jsonl', '_%s.jsonl' % timestamp)
					)
					os.rename(file_path, rotated_path)
					# Start a new empty file for the current day
					with open(file_path, 'w', encoding='utf-8') as f:
						pass
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
			return False
		return True

	def cleanup_old_logs(self, max_age_days=None):
		"""Remove event log files older than max_age_days.

		Args:
			max_age_days (int): Maximum age in days. Defaults to self.max_age_days (30).

		Returns:
			int: Number of files removed.
		"""
		if max_age_days is None:
			max_age_days = self.max_age_days
		removed = 0
		try:
			self.initialize()
			if not control.existsPath(self.storage_path):
				return removed
			cutoff = datetime.now() - timedelta(days=max_age_days)
			files = control.listDir(self.storage_path)[1]
			for file_name in files:
				if not file_name.endswith('.jsonl'):
					continue
				# Extract date from filename: events_YYYY-MM-DD.jsonl
				match = re.search(r'events_(\d{4}-\d{2}-\d{2})\.jsonl', file_name)
				if not match:
					continue
				file_date = datetime.strptime(match.group(1), '%Y-%m-%d')
				if file_date < cutoff:
					file_path = control.joinPath(self.storage_path, file_name)
					try:
						os.remove(file_path)
						removed += 1
					except Exception:
						from resources.lib.modules import log_utils
						log_utils.error()
		except Exception:
			from resources.lib.modules import log_utils
			log_utils.error()
		return removed