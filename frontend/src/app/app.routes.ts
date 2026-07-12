import { Routes } from '@angular/router';
import { SearchPageComponent } from './search-page/search-page.component';
import { HistoryPageComponent } from './history-page/history-page.component';
import { StatsPageComponent } from './stats-page/stats-page.component';
import { LoginPageComponent } from './login-page/login-page.component';
import { authGuard } from './auth/auth.guard';

export const routes: Routes = [
  { path: 'login', component: LoginPageComponent },
  { path: '', component: SearchPageComponent, canActivate: [authGuard] },
  { path: 'history', component: HistoryPageComponent, canActivate: [authGuard] },
  { path: 'stats', component: StatsPageComponent, canActivate: [authGuard] },
  { path: '**', redirectTo: '' },
];
