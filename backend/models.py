"""
Models for the video watched history
"""

from pydantic import BaseModel
from typing import List, Dict
from datetime import date

class VideoWatchedEntry(BaseModel):
    author: str
    timestamp: int

class CreatorStats(BaseModel):
    author: str
    video_count: int

class SummaryStats(BaseModel):
    total_videos: int
    total_creators: int
    top_creators: List[CreatorStats]
    by_creator: Dict[str, int]

class VideoWatchedHistory(BaseModel):
    impressions_history_videos_watched: List[VideoWatchedEntry]

class DailyWatchStats(BaseModel):
    date: date
    video_count: int