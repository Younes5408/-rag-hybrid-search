import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface QueryResponse {
  answer: string;
  sources: string[];
  retrieval_ms: number;
  generation_ms: number;
}

@Injectable({ providedIn: 'root' })
export class RagService {
  // Single-origin: nginx proxies /api/* -> backend in Docker; ng serve proxies via proxy.conf.json in dev.
  private readonly apiUrl = '/api/query';

  constructor(private http: HttpClient) {}

  query(question: string): Observable<QueryResponse> {
    return this.http.post<QueryResponse>(this.apiUrl, { question });
  }
}
