import { Routes } from '@angular/router';
import { SearchPageComponent } from './search-page/search-page.component';
import { HistoryPageComponent } from './history-page/history-page.component';
import { StatsPageComponent } from './stats-page/stats-page.component';

export const routes: Routes = [
  { path: '', component: SearchPageComponent },
  { path: 'history', component: HistoryPageComponent },
  { path: 'stats', component: StatsPageComponent },
  { path: '**', redirectTo: '' },
];
