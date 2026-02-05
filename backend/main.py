from fastapi import FastAPI, status
from typing import List

from .models import VideoWatchedEntry, SummaryStats, CreatorStats
from .services import load_raw_entries, aggregate_by_creator, compute_summary

app = FastAPI(title="Instagram Watch Analytics API")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/videos", response_model=List[VideoWatchedEntry])
def get_videos():
    return load_raw_entries()
    
@app.get("/summary", response_model=SummaryStats)
def get_summary():
    entries = load_raw_entries()
    return compute_summary(entries)

@app.get("/creators", response_model=List[CreatorStats])
def get_creators(top_n: int=15):
    entries = load_raw_entries()
    counter = aggregate_by_creator(entries)
    sorted_creators = [
        CreatorStats(author=author, video_count=count)
        for author, count in counter.most_common(top_n)
    ]
    return sorted_creators