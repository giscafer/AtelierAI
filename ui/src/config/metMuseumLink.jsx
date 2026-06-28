export const MET_MUSEUM_URL = 'https://www.metmuseum.org/';

export const MET_LINK_CLASS =
  'font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary';

export const MET_LINK_TRANS_COMPONENTS = {
  metLink: (
    <a
      href={MET_MUSEUM_URL}
      target="_blank"
      rel="noopener noreferrer"
      className={MET_LINK_CLASS}
    />
  ),
};
