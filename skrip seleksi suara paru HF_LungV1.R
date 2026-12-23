# Ubah ke lokasi folder hasil ekstrak HF_Lung_V1 (mis. "HF_Lung_V1/train")
folder <- "C:/Users/fbiha/Downloads/HF_Lung_V1-master/HF_Lung_V1-master/train"

label_files <- list.files(folder, pattern = "_label\\.txt$", full.names = TRUE, recursive = TRUE)

scan_label <- function(f) {
  lines <- trimws(readLines(f, warn = FALSE))
  lines <- lines[nzchar(lines)]
  if (length(lines) == 0) return(NULL)
  
  tags <- tolower(vapply(strsplit(lines, "\\s+"), `[`, character(1), 1))
  wav_name <- sub("_label\\.txt$", ".wav", basename(f))
  
  data.frame(
    file      = wav_name,
    is_steth  = grepl("^steth_", wav_name, ignore.case = TRUE),
    n_I       = sum(tags == "i"),
    n_E       = sum(tags == "e"),
    n_wheeze  = sum(tags == "wheeze"),
    n_rhonchi = sum(tags == "rhonchi"),
    n_stridor = sum(tags == "stridor"),
    n_crackle = sum(tags == "d"),
    stringsAsFactors = FALSE
  )
}

df <- do.call(rbind, lapply(label_files, scan_label))

# Fokus ke rekaman stetoskop (steth_) dengan 3-6 siklus napas jelas
steth <- subset(df, is_steth & n_I >= 3 & n_I <= 6 & n_E >= 3)

# 1. Normal Vesicular (0 suara tambahan)
normal_top <- head(subset(steth, n_wheeze == 0 & n_rhonchi == 0 & n_stridor == 0 & n_crackle == 0), 10)

# 2. Wheeze murni (paling padat kejadiannya)
w <- subset(steth, n_wheeze >= 3 & n_rhonchi == 0 & n_stridor == 0 & n_crackle == 0)
wheeze_top <- head(w[order(-w$n_wheeze), ], 10)

# 3. Rhonchi murni
r <- subset(steth, n_rhonchi >= 3 & n_wheeze == 0 & n_stridor == 0 & n_crackle == 0)
rhonchi_top <- head(r[order(-r$n_rhonchi), ], 10)

# 4. Crackles (D) murni — dengarkan untuk pilah fine vs. coarse
d <- subset(steth, n_crackle >= 4 & n_wheeze == 0 & n_rhonchi == 0 & n_stridor == 0)
crackle_top <- head(d[order(-d$n_crackle), ], 10)

# 5. Stridor murni (prioritaskan steth_, lalu jumlah kejadian)
s <- subset(df, n_stridor >= 2 & n_wheeze == 0 & n_rhonchi == 0 & n_crackle == 0)
stridor_top <- head(s[order(!s$is_steth, -s$n_stridor), ], 10)

list(
  Normal_Vesicular = normal_top$file,
  Wheeze_Pure      = wheeze_top$file,
  Rhonchi_Pure     = rhonchi_top$file,
  Crackles_D_Pure  = crackle_top$file,
  Stridor_Pure     = stridor_top$file
)