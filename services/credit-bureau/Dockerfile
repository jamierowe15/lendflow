# Multi-stage build: compile in a full Go image, ship a tiny static binary.
FROM golang:1.22-alpine AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /out/credit-bureau .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/credit-bureau /credit-bureau
EXPOSE 8081
USER nonroot:nonroot
ENTRYPOINT ["/credit-bureau"]
