import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RagService, QueryResponse } from './rag.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './app.component.html',
  styleUrl: './app.component.css',
})
export class AppComponent {
  question = '';
  result?: QueryResponse;
  loading = false;
  error = '';

  constructor(private rag: RagService) {}

  ask(): void {
    const q = this.question.trim();
    if (!q) return;
    this.loading = true;
    this.error = '';
    this.result = undefined;
    this.rag.query(q).subscribe({
      next: (r) => {
        this.result = r;
        this.loading = false;
      },
      error: () => {
        this.error = 'Request failed — is the API running on :8000?';
        this.loading = false;
      },
    });
  }
}
