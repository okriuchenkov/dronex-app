import { useId, useLayoutEffect, useRef, useState } from 'react';

import { suggestAddresses, useApi, type AddressSuggestion } from '@/api';

import { Icon } from '../Icon/Icon';
import { Problem } from '../OrderDeliveryPage/Problem';
import s from './AddressField.module.css';

interface AddressFieldProps {
  initial: string;
  error?: string; // out-of-zone message from the API (field "address")
  onSelect: (a: AddressSuggestion) => void;
  disabled?: boolean;
  onEdit: () => void; // the user changed the text: the chosen address (and its error) no longer apply
}

export const AddressField = ({ initial, error, disabled, onSelect, onEdit }: AddressFieldProps) => {
  const [text, setText] = useState(initial);
  const [typed, setTyped] = useState(false);
  const [picked, setPicked] = useState(false); // a suggestion was chosen: its list is done with
  const id = useId();
  const box = useRef<HTMLTextAreaElement>(null);
  // a textarea so a long address wraps to a second line; it grows with its text
  useLayoutEffect(() => {
    const el = box.current;
    if (el) {
      el.style.height = 'auto';
      el.style.height = `${el.scrollHeight}px`;
    }
  }, [text]);
  const query = text.trim();
  const { data: found, loading, error: failed, reload } = useApi(
    () => (typed && query ? suggestAddresses(query) : Promise.resolve([])),
    [typed, query],
    false, // a realtime message or any mutation elsewhere must not redo the search: it would drop the error and the Try again button under the user's finger
  );

  const change = (v: string) => {
    setText(v);
    setTyped(true);
    setPicked(false);
    onEdit();
  };

  return (
    <div>
      <div className={`${s.field} ${error ? s.invalid : ''}`}>
        <Icon src="/search_icon.svg" size={20} />
        <textarea
          ref={box}
          rows={1}
          className={s.input}
          value={text}
          onChange={(e) => change(e.target.value.replace(/\n/g, ' '))}
          onKeyDown={(e) => e.key === 'Enter' && e.preventDefault()}
          placeholder="Enter delivery address"
          aria-label="Enter delivery address"
          autoComplete="off"
          autoFocus={!initial}
          disabled={disabled}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? id : undefined}
        />
        {text && !disabled && (
          <button type="button" className={s.clear} aria-label="Clear address" onClick={() => change('')}>
            <Icon src="/close_menu_icon.svg" size={14} />
          </button>
        )}
      </div>
      {error ? (
        <div id={id} className={s.fieldError}>
          <p className={s.errorText}>{error}</p>
          <p className={s.muted}>Choose an address south of Houston St</p>
        </div>
      ) : picked ? null : !typed || !query ? (
        <p className={s.hint}>Start typing a street and number in Lower Manhattan.</p>
      ) : failed ? (
        <Problem title="Couldn't load suggestions" onRetry={reload} />
      ) : loading && !found?.length ? null : found?.length ? (
        <ul className={s.suggestions}>
          {found.map((a) => {
            const [street, ...rest] = a.label.split(', ');
            return (
              <li key={a.label}>
                <button type="button" className={s.suggestion} onClick={() => { setText(a.label); setPicked(true); onSelect(a); }}>
                  <Icon src="/icons/pin.svg" size={18} />
                  <span>
                    <span className={s.name}>{street}</span>
                    <span className={s.sub}>{rest.join(', ')}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className={s.empty}>
          <p className={s.problemTitle}>No addresses found</p>
          <p className={s.muted}>Check the spelling or try a street name.</p>
        </div>
      )}
    </div>
  );
};
