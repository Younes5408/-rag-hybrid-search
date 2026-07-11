import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HistoryService } from '../history.service';

@Component({
  selector: 'app-stats-page',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './stats-page.component.html',
  styleUrl: './stats-page.component.css',
})
export class StatsPageComponent {
  clearArmed = false;

  constructor(public history: HistoryService) {}

  // Two-click confirm: first click arms, second clears.
  clear(): void {
    if (!this.clearArmed) {
      this.clearArmed = true;
      return;
    }
    this.history.clear();
    this.clearArmed = false;
  }
}
