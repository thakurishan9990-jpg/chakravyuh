import React, { useState, useRef, useEffect } from "react";
import { ChevronDown, Check } from "lucide-react";
import { motion, AnimatePresence, useReducedMotion } from "framer-motion";
import "./select.css";
export default function Select({
  children,
  value,
  onChange,
  disabled,
  "aria-label": label,
}) {
  const [open, setOpen] = useState(false),
    [index, setIndex] = useState(0),
    root = useRef(),
    trigger = useRef(),
    list = useRef(),
    quiet = useReducedMotion();
  const options = React.Children.toArray(children).map((el) => ({
    value: String(el.props.value ?? el.props.children),
    label: el.props.children,
  }));
  const selected = Math.max(
    0,
    options.findIndex((o) => o.value === String(value)),
  );
  function show() {
    setIndex(selected);
    setOpen(true);
  }
  function choose(i) {
    if (!options[i]) return;
    onChange?.({ target: { value: options[i].value } });
    setOpen(false);
    trigger.current?.focus();
  }
  useEffect(() => {
    if (!open) return;
    const outside = (e) => {
      if (!root.current?.contains(e.target)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);
  useEffect(() => {
    if (open)
      list.current?.children[index]?.scrollIntoView({ block: "nearest" });
  }, [open, index]);
  function key(e) {
    if (e.key === "Escape") {
      setOpen(false);
      return;
    }
    if (e.key === "Tab") {
      setOpen(false);
      return;
    }
    if (["ArrowDown", "ArrowUp", "Home", "End", "Enter", " "].includes(e.key)) {
      e.preventDefault();
      if (!open) {
        show();
        return;
      }
      if (e.key === "Enter" || e.key === " ") {
        choose(index);
        return;
      }
      setIndex((i) =>
        e.key === "Home"
          ? 0
          : e.key === "End"
            ? options.length - 1
            : Math.max(
                0,
                Math.min(
                  options.length - 1,
                  i + (e.key === "ArrowDown" ? 1 : -1),
                ),
              ),
      );
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey) {
      const i = options.findIndex((o) =>
        String(o.label).toLowerCase().startsWith(e.key.toLowerCase()),
      );
      if (i >= 0) {
        setIndex(i);
        setOpen(true);
      }
    }
  }
  return (
    <div className="select3" ref={root}>
      <button
        ref={trigger}
        type="button"
        className="selectTrigger"
        disabled={disabled}
        role="combobox"
        aria-label={label}
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={() => (open ? setOpen(false) : show())}
        onKeyDown={key}
      >
        {options[selected]?.label}
        <ChevronDown className={open ? "turned" : ""} />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div
            className="selectPop"
            initial={{ opacity: 0, y: quiet ? 0 : -8, scale: quiet ? 1 : 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: quiet ? 0 : -5 }}
            transition={{ duration: quiet ? 0 : 0.18 }}
          >
            <div
              className="selectList"
              role="listbox"
              aria-label={label}
              ref={list}
            >
              {options.map((o, i) => (
                <button
                  type="button"
                  role="option"
                  aria-selected={i === selected}
                  tabIndex={-1}
                  key={o.value}
                  className={index === i ? "pointed" : ""}
                  onPointerMove={() => setIndex(i)}
                  onClick={() => choose(i)}
                >
                  {o.label}
                  {i === selected && <Check size={16} />}
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
