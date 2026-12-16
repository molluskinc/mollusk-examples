## Tests of the Mollusk Geocoder method that make no HTTP query
## (the httr calls are replaced with local stand-ins)

mollusk_ok_json <- '{"request_id":"r","result":{"code":"OK","accuracy":"rooftop","lat":30.000203,"lon":-139.998951,
  "confidence":0.95,"county_fips":"99001","parcel_id":"99001.12-0034","address":{"house_number":"10","street":"Main St",
  "city":"Springfield","state":"ZZ","zip":"00001","formatted":"10 Main St, Springfield, ZZ 00001"},"corrections":[],
  "notes":["zip_corrected"]},"data_version":"2026m12d","code_version":"0.1.0","attribution":["Public parcel, building footprint and address data"]}'

mollusk_no_match_json <- '{"request_id":"r","result":{"code":"NO_MATCH","confidence":0,"notes":["unknown_city"],
  "address":{"street":"Nowhere Rd"}},"data_version":"d","code_version":"c","attribution":["a"]}'

mollusk_response <- function(url, body, status = 200L, headers = list()) {
  structure(
    list(
      url = url, status_code = status,
      headers = structure(c(list(`content-type` = "application/json"), headers), class = c("insensitive", "list")),
      content = charToRaw(body), request = list(url = url)
    ),
    class = "response"
  )
}

test_that("mollusk reference data", {
  expect_equal(get_setting_value(tidygeocoder::api_key_reference, "mollusk", "env_var"), "MOLLUSK_API_KEY")
  expect_equal(get_batch_limit("mollusk"), 10000)
  expect_true("mollusk" %in% names(tidygeocoder:::batch_func_map))
  expect_true("mollusk" %in% names(tidygeocoder:::reverse_batch_func_map))
  expect_equal(get_api_url("mollusk"), "https://geocoder.mollusk.io/v1/geocode")
  expect_equal(get_api_url("mollusk", reverse = TRUE), "https://geocoder.mollusk.io/v1/reverse")
  expect_equal(get_mollusk_url(batch = TRUE), "https://geocoder.mollusk.io/v1/geocode/bulk")
})

test_that("mollusk query parameters", {
  q <- get_api_query("mollusk", list(street = "10 Main St", city = "Springfield", state = "ZZ", postalcode = "00001", api_key = "k"))
  expect_equal(q, list(street = "10 Main St", city = "Springfield", state = "ZZ", zip = "00001", mollusk_api_key = "k"))
  # country and limit have no Mollusk parameter
  expect_equal(get_api_query("mollusk", list(address = "x", country = "US", limit = 1)), list(address = "x"))
})

test_that("mollusk no_query", {
  res <- geo(c("10 Main St, Springfield, ZZ", "20 Oak Ave, Springfield, ZZ"), method = "mollusk", no_query = TRUE)
  expect_equal(nrow(res), 2)
  expect_true(all(is.na(res$lat)))
  rev <- reverse_geo(lat = c(30, 31), long = c(-97, -98), method = "mollusk", no_query = TRUE)
  expect_equal(nrow(rev), 2)
})

test_that("mollusk single results", {
  r <- extract_results("mollusk", jsonlite::fromJSON(mollusk_ok_json), full_results = TRUE)
  expect_equal(r[[1]], 30.000203)
  expect_equal(r[[2]], -139.998951)
  expect_equal(r$code, "OK")
  expect_equal(r$accuracy, "rooftop")
  expect_equal(r$address.formatted, "10 Main St, Springfield, ZZ 00001")
  expect_equal(r$notes[[1]], "zip_corrected")

  short <- extract_results("mollusk", jsonlite::fromJSON(mollusk_ok_json), full_results = FALSE)
  expect_equal(ncol(short), 2)

  na <- extract_results("mollusk", jsonlite::fromJSON(mollusk_no_match_json), full_results = TRUE)
  expect_true(is.na(na[[1]]))
})

test_that("mollusk reverse results", {
  r <- extract_reverse_results("mollusk", jsonlite::fromJSON(mollusk_ok_json), full_results = TRUE)
  expect_equal(r[[1]], "10 Main St, Springfield, ZZ 00001")
  expect_equal(r$mollusk_lat, 30.000203) # lat/lon of the answer are prefixed
  expect_false("address.formatted" %in% names(r))
  na <- extract_reverse_results("mollusk", jsonlite::fromJSON(mollusk_no_match_json))
  expect_true(is.na(na[[1]]))
})

test_that("mollusk errors are shown", {
  expect_message(
    extract_errors_from_results("mollusk", '{"error":{"code":"invalid_key","message":"Send a valid API key.","request_id":"r"}}', FALSE),
    "invalid_key: Send a valid API key."
  )
})

test_that("mollusk sends the key in the Authorization header, not in the URL", {
  skip_if_not(utils::packageVersion("testthat") >= "3.1.7")
  seen <- NULL
  Sys.setenv(MOLLUSK_API_KEY = "mgk_test_abc")
  testthat::local_mocked_bindings(
    GET = function(url, ..., query = list()) {
      seen <<- list(url = url, query = query, config = list(...))
      mollusk_response(url, mollusk_ok_json)
    },
    .package = "httr"
  )
  res <- geo("10 Main St, Springfield, ZZ 00001", method = "mollusk", full_results = TRUE)
  expect_equal(res$lat, 30.000203)
  expect_equal(res$code, "OK")
  expect_equal(seen$url, "https://geocoder.mollusk.io/v1/geocode")
  expect_equal(seen$query, list(address = "10 Main St, Springfield, ZZ 00001"))
  expect_equal(seen$config[[1]]$headers[["Authorization"]], "Bearer mgk_test_abc")
})

test_that("mollusk batch geocoding", {
  skip_if_not(utils::packageVersion("testthat") >= "3.1.7")
  Sys.setenv(MOLLUSK_API_KEY = "mgk_test_abc")
  calls <- list()
  testthat::local_mocked_bindings(
    POST = function(url, ..., body = NULL, encode = NULL) {
      calls[[length(calls) + 1]] <<- list(url = url, body = body, config = list(...))
      items <- body$addresses
      results <- lapply(seq_along(items), function(i) {
        a <- items[[i]]
        text <- if (is.null(a$address)) a$street else a$address
        if (grepl("Nowhere", text)) {
          return(list(index = i - 1, id = a$id, code = "NO_MATCH", confidence = 0))
        }
        if (grepl("slow", text) && length(calls) == 1) {
          return(list(index = i - 1, id = a$id, error = list(code = "not_answered", message = "again")))
        }
        list(
          index = i - 1, id = a$id, code = "OK", accuracy = "rooftop", lat = 30 + i / 1000, lon = -140,
          confidence = 0.9, address = list(formatted = toupper(text)), corrections = list()
        )
      })
      json <- jsonlite::toJSON(list(request_id = "r", results = results, attribution = list("a")), auto_unbox = TRUE)
      mollusk_response(url, as.character(json), headers = list(`x-ratelimit-limit` = "100000"))
    },
    .package = "httr"
  )
  addrs <- c("10 Main St, Springfield, ZZ", "1 Nowhere Rd, Springfield, ZZ", "3 slow St, Springfield, ZZ")
  res <- geo(addrs, method = "mollusk", full_results = TRUE, mode = "batch")
  expect_equal(nrow(res), 3)
  expect_equal(res$lat[1], 30.001)
  expect_true(is.na(res$lat[2]))
  expect_equal(res$code[2], "NO_MATCH")
  expect_equal(res$address.formatted[3], "3 SLOW ST, SPRINGFIELD, ZZ")
  expect_equal(length(calls), 2) # the not_answered item is sent once more
  expect_equal(calls[[1]]$url, "https://geocoder.mollusk.io/v1/geocode/bulk")
  expect_equal(calls[[1]]$body$addresses[[1]], list(id = 0, address = "10 Main St, Springfield, ZZ"))
  expect_equal(calls[[1]]$config[[1]]$headers[["Authorization"]], "Bearer mgk_test_abc")
  expect_equal(length(calls[[2]]$body$addresses), 1)

  # address components are renamed to the API's names (postalcode -> zip)
  calls <- list()
  res2 <- geo(street = c("10 Main St", "20 Oak Ave"), postalcode = c("00001", NA), method = "mollusk", mode = "batch")
  expect_equal(calls[[1]]$body$addresses[[1]], list(id = 0, street = "10 Main St", zip = "00001"))
  expect_equal(calls[[1]]$body$addresses[[2]], list(id = 1, street = "20 Oak Ave"))
})

test_that("mollusk reverse batch geocoding and a 429", {
  skip_if_not(utils::packageVersion("testthat") >= "3.1.7")
  Sys.setenv(MOLLUSK_API_KEY = "mgk_test_abc")
  n <- 0
  testthat::local_mocked_bindings(
    POST = function(url, ..., body = NULL, encode = NULL) {
      n <<- n + 1
      if (n == 1) {
        return(mollusk_response(url, '{"error":{"code":"rate_limited","message":"m","request_id":"r"}}', 429L, list(`retry-after` = "0")))
      }
      results <- lapply(seq_along(body$points), function(i) {
        p <- body$points[[i]]
        list(index = i - 1, id = p$id, code = "OK", accuracy = "inside_parcel", lat = p$lat, lon = p$lon, confidence = 1,
             address = list(formatted = paste("ADDRESS", i)), corrections = list())
      })
      json <- jsonlite::toJSON(list(request_id = "r", results = results, attribution = list("a")), auto_unbox = TRUE, digits = NA)
      mollusk_response(url, as.character(json))
    },
    .package = "httr"
  )
  res <- reverse_geo(lat = c(30.1, 30.2), long = c(-97.1, -97.2), method = "mollusk", mode = "batch",
                     full_results = TRUE, custom_query = list(inside_parcel = TRUE))
  expect_equal(n, 2)
  expect_equal(res$address, c("ADDRESS 1", "ADDRESS 2"))
  expect_equal(res$accuracy, c("inside_parcel", "inside_parcel"))
  expect_equal(res$mollusk_lat, c(30.1, 30.2))
})

Sys.unsetenv("MOLLUSK_API_KEY")
