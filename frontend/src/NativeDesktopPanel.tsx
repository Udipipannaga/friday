import {FreefallFloat} from './FreefallFloat';
import {OpenUltronPanel} from './OpenUltronPanel';

export function NativeDesktopPanel() {
  return <article className="settings-card">
    <FreefallFloat/>
    <OpenUltronPanel/>
    <p className="small muted">FRIDAY uses separately verified local components. <a href="https://github.com/walidboulanouar/freefall" target="_blank" rel="noreferrer noopener">Freefall (MIT), pinned upstream source</a>.</p>
  </article>;
}
