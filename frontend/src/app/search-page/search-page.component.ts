import { Component, HostListener, OnInit, ViewChild, ElementRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RagService, QueryResponse } from '../rag.service';
import { HistoryService } from '../history.service';

@Component({
  selector: 'app-search-page',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './search-page.component.html',
  styleUrl: './search-page.component.css',
})
export class SearchPageComponent implements OnInit {
  question = '';
  result?: QueryResponse;
  loading = false;
  error = '';
  fromHistory = false;

  @ViewChild('searchInput') searchInput?: ElementRef<HTMLInputElement>;

  constructor(private rag: RagService, private history: HistoryService) {}

  ngOnInit(): void {
    // Arriving from the History tab: show the stored entry, no re-query.
    const sel = this.history.selected;
    if (sel) {
      this.history.selected = undefined;
      this.question = sel.question;
      this.result = {
        answer: sel.answer, sources: sel.sources,
        retrieval_ms: sel.retrieval_ms, generation_ms: sel.generation_ms,
      };
      this.fromHistory = true;
    }
  }

  // SaaS affordance: "/" focuses the search box (unless already typing in a field).
  @HostListener('document:keydown./', ['$event'])
  focusSearch(ev: KeyboardEvent): void {
    const target = ev.target as HTMLElement;
    if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA') return;
    ev.preventDefault();
    this.searchInput?.nativeElement.focus();
  }

  ask(): void {
    const q = this.question.trim();
    if (!q) return;
    this.loading = true;
    this.error = '';
    this.result = undefined;
    this.fromHistory = false;
    this.rag.query(q).subscribe({
      next: (r) => {
        this.result = r;
        this.loading = false;
        this.history.add({ question: q, ...r, timestamp: Date.now() });
      },
      error: () => {
        this.error = 'Request failed — is the API reachable?';
        this.loading = false;
      },
    });
  }
}
