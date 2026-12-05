import { Combobox, Group, type StyleProp, Text, TextInput, useCombobox } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { Search } from "lucide-react";
import { useState } from "react";

import { useStockSearch } from "../api/queries";
import type { StockMatch } from "../api/types";

interface Props {
  onSelect: (stock: StockMatch) => void;
  placeholder?: string;
  w?: StyleProp<React.CSSProperties["width"]>;
}

/** Search the local instruments table by symbol or name. */
export function StockSearch({ onSelect, placeholder = "Search stocks", w = 320 }: Props) {
  const combobox = useCombobox({ onDropdownClose: () => combobox.resetSelectedOption() });
  const [query, setQuery] = useState("");
  const [debounced] = useDebouncedValue(query, 200);
  const { data = [] } = useStockSearch(debounced);

  return (
    <Combobox
      store={combobox}
      withinPortal
      onOptionSubmit={(symbol) => {
        const stock = data.find((s) => s.symbol === symbol);
        if (stock) onSelect(stock);
        setQuery("");
        combobox.closeDropdown();
      }}
    >
      <Combobox.Target>
        <TextInput
          w={w}
          aria-label="Search stocks"
          leftSection={<Search size={16} />}
          placeholder={placeholder}
          value={query}
          onChange={(e) => {
            setQuery(e.currentTarget.value);
            combobox.openDropdown();
            combobox.updateSelectedOptionIndex();
          }}
          onFocus={() => query && combobox.openDropdown()}
          onBlur={() => combobox.closeDropdown()}
        />
      </Combobox.Target>
      <Combobox.Dropdown hidden={data.length === 0}>
        <Combobox.Options mah={320} style={{ overflowY: "auto" }}>
          {data.map((s) => (
            <Combobox.Option value={s.symbol} key={s.symbol}>
              <Group justify="space-between" wrap="nowrap" gap="sm">
                <Text size="sm" fw={600}>
                  {s.symbol}
                </Text>
                <Text size="xs" c="dimmed" truncate>
                  {s.name}
                </Text>
              </Group>
            </Combobox.Option>
          ))}
        </Combobox.Options>
      </Combobox.Dropdown>
    </Combobox>
  );
}
