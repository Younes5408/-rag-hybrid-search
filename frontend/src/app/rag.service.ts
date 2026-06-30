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
  // CORS is enabled on the API for http://localhost:4200 (see rag/api.py)
  private readonly apiUrl = 'http://localhost:8000/query';

  constructor(private http: HttpClient) {}

  query(question: string): Observable<QueryResponse> {
    return this.http.post<QueryResponse>(this.apiUrl, { question });
  }
}
