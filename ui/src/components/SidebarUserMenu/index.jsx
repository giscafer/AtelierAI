import { Link, useNavigate } from 'react-router';
import { useTranslation } from 'react-i18next';
import { ChevronUp, LogOut, MessageSquare, Shield, UserCircle } from 'lucide-react';

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import { cn } from '@/lib/utils';

function userInitial(profile) {
  const name = profile?.display_name || profile?.email || '?';
  return name.charAt(0).toUpperCase();
}

export default function SidebarUserMenu({ className }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { isAuthenticated, profile, isAdmin, signOut, authDisabled } = useAuth();

  if (!isAuthenticated) {
    if (authDisabled) return null;
    return (
      <Link
        to="/login"
        className={cn(
          'flex items-center gap-3 rounded-xl border border-border bg-background/60 px-3 py-2.5 text-sm font-medium transition-colors hover:bg-secondary',
          className,
        )}
      >
        <UserCircle className="h-8 w-8 text-muted-foreground" />
        <span>{t('auth.signIn')}</span>
      </Link>
    );
  }

  const displayName = profile?.display_name || profile?.email || t('account.guest');

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          className={cn(
            'flex w-full items-center gap-3 rounded-xl border border-border/80 bg-background/60 px-3 py-2.5 text-left transition-colors hover:bg-secondary/80 data-[state=open]:bg-secondary/80',
            className,
          )}
        >
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 font-serif text-sm font-semibold text-primary">
            {userInitial(profile)}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-foreground">{displayName}</span>
            {profile?.email && profile.email !== displayName && (
              <span className="block truncate text-xs text-muted-foreground">{profile.email}</span>
            )}
          </span>
          <ChevronUp className="h-4 w-4 shrink-0 text-muted-foreground" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" side="top" className="w-56">
        <DropdownMenuItem onSelect={() => navigate('/account')}>
          <UserCircle className="mr-2 h-4 w-4" />
          {t('nav.account')}
        </DropdownMenuItem>
        <DropdownMenuItem onSelect={() => navigate('/feedback')}>
          <MessageSquare className="mr-2 h-4 w-4" />
          {t('nav.feedback')}
        </DropdownMenuItem>
        {isAdmin && (
          <DropdownMenuItem onSelect={() => navigate('/admin')}>
            <Shield className="mr-2 h-4 w-4" />
            {t('nav.admin')}
          </DropdownMenuItem>
        )}
        {!authDisabled && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              className="text-destructive focus:text-destructive"
              onSelect={() => signOut()}
            >
              <LogOut className="mr-2 h-4 w-4" />
              {t('auth.signOut')}
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
