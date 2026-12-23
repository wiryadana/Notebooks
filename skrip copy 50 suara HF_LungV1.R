# 1. Tentukan folder sumber (sama seperti skrip sebelumnya) & folder tujuan
src_folder <- "C:/Users/fbiha/Downloads/HF_Lung_V1-master/HF_Lung_V1-master/train"
dst_folder <- "C:/Users/fbiha/Downloads/HF_Lung_V1-master/HF_Lung_V1-master/selected"

# FALSE = salin saja (lebih aman, dataset asli utuh)
# TRUE  = pindahkan (hapus dari folder asal setelah berhasil disalin)
move_files <- FALSE

# 2. Daftar file hasil penyaringan Anda
selected <- list(
  Normal_Vesicular = c(
    "steth_20180816_11_09_13.wav", "steth_20180816_11_09_35.wav", "steth_20180816_11_20_19.wav",
    "steth_20180816_11_21_17.wav", "steth_20180816_11_22_02.wav", "steth_20180816_11_24_25.wav",
    "steth_20180824_13_48_30.wav", "steth_20180824_13_49_32.wav", "steth_20180901_09_52_47.wav",
    "steth_20180901_09_53_48.wav"
  ),
  Wheeze_Pure = c(
    "steth_20181210_09_03_07.wav", "steth_20190102_10_08_27.wav", "steth_20181210_09_03_27.wav",
    "steth_20190102_10_09_05.wav", "steth_20181001_11_02_11.wav", "steth_20190531_15_06_07.wav",
    "steth_20190616_14_37_45.wav", "steth_20181017_12_47_54.wav", "steth_20190128_09_06_36.wav",
    "steth_20190128_09_07_13.wav"
  ),
  Rhonchi_Pure = c(
    "steth_20190618_15_19_49.wav", "steth_20190128_12_21_53.wav", "steth_20190128_12_22_11.wav",
    "steth_20190128_12_36_04.wav", "steth_20190128_12_36_22.wav", "steth_20190128_12_37_04.wav",
    "steth_20190131_11_28_35.wav", "steth_20190503_15_28_30.wav", "steth_20190716_12_14_24.wav",
    "steth_20181113_12_47_56.wav"
  ),
  Crackles_D_Pure = c(
    "steth_20190516_14_24_19.wav", "steth_20190610_01_22_52.wav", "steth_20190626_10_47_00.wav",
    "steth_20190720_15_08_36.wav", "steth_20190507_14_02_43.wav", "steth_20190516_14_22_32.wav",
    "steth_20190516_14_24_58.wav", "steth_20190516_14_25_25.wav", "steth_20190623_14_00_38.wav",
    "steth_20190626_12_02_15.wav"
  ),
  Stridor_Pure = c(
    "steth_20180908_17_02_53.wav", "steth_20190308_12_14_05.wav", "steth_20190516_14_50_11.wav",
    "steth_20180816_11_07_07.wav", "steth_20180908_17_02_16.wav", "steth_20190308_13_19_51.wav",
    "steth_20180901_10_19_28.wav", "steth_20180901_10_19_46.wav", "steth_20190109_13_30_15.wav",
    "steth_20190630_12_40_50.wav"
  )
)

# 3. Indeks seluruh file .wav di folder sumber (termasuk subfolder)
all_wavs <- list.files(src_folder, pattern = "\\.wav$", full.names = TRUE, recursive = TRUE)
wav_index <- setNames(all_wavs, basename(all_wavs))

# 4. Proses salin / pindah per kategori
for (cat_name in names(selected)) {
  cat_dir <- file.path(dst_folder, cat_name)
  dir.create(cat_dir, recursive = TRUE, showWarnings = FALSE)
  
  files <- selected[[cat_name]]
  src_paths <- unname(wav_index[files])
  found <- !is.na(src_paths)
  
  if (any(found)) {
    ok <- file.copy(src_paths[found], file.path(cat_dir, files[found]), overwrite = TRUE)
    if (move_files && any(ok)) {
      file.remove(src_paths[found][ok])
    }
    message(sprintf("[%s] Berhasil: %d / %d file", cat_name, sum(ok), length(files)))
  }
  
  if (any(!found)) {
    warning(sprintf("[%s] Tidak ditemukan: %s", cat_name, paste(files[!found], collapse = ", ")))
  }
}