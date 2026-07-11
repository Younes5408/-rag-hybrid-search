import { Injectable } from '@angular/core';

export interface HistoryEntry {
  question: string;
  answer: string;
  sources: string[];
  retrieval_ms: number;
  generation_ms: number;
  timestamp: number;
}

export interface HistoryStats {
  total: number;
  avgRetrievalMs: number;
  avgGenerationMs: number;
  refusalRate: number; // percent 0-100
}

const STORAGE_KEY = 'rag-history';
const MAX_ENTRIES = 50;

@Injectable({ providedIn: 'root' })
export class HistoryService {
  /** Set by the History page, consumed (and cleared) by the Search page. */
  selected?: HistoryEntry;

  private entries: HistoryEntry[] = this.load();

  list(): HistoryEntry[] {
    return this.entries;
  }

  add(e: HistoryEntry): void {
    this.entries = [e, ...this.entries].slice(0, MAX_ENTRIES);
    this.save();
  }

  isRefusal(e: HistoryEntry): boolean {
    return e.sources.length === 0;
  }

  stats(): HistoryStats {
    const n = this.entries.length;
    if (n === 0) return { total: 0, avgRetrievalMs: 0, avgGenerationMs: 0, refusalRate: 0 };
    const sum = (f: (e: HistoryEntry) => number) => this.entries.reduce((a, e) => a + f(e), 0);
    return {
      total: n,
      avgRetrievalMs: Math.round(sum((e) => e.retrieval_ms) / n),
      avgGenerationMs: Math.round(sum((e) => e.generation_ms) / n),
      refusalRate: Math.round((this.entries.filter((e) => this.isRefusal(e)).length / n) * 100),
    };
  }

  clear(): void {
    this.entries = [];
    this.save();
  }

  // localStorage may be unavailable (quota, disabled): degrade to in-memory silently.
  private load(): HistoryEntry[] {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
    } catch {
      return [];
    }
  }

  private save(): void {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(this.entries));
    } catch {
      /* in-memory only */
    }
  }
}
