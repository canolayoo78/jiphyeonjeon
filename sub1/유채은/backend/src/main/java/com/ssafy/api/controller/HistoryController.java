package com.ssafy.api.controller;

import java.util.List;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.ssafy.api.response.ConferenceHistoryRes;
import com.ssafy.api.service.HistoryService;
import com.ssafy.common.auth.SsafyUserDetails;

import io.swagger.annotations.Api;
import io.swagger.annotations.ApiOperation;
import springfox.documentation.annotations.ApiIgnore;

@Api(value = "이력 API", tags = {"History"})
@RestController
@RequestMapping("/api/v1/histories")
public class HistoryController {
    @Autowired
    private HistoryService historyService;

    @GetMapping
    @ApiOperation(value = "지난 회의 이력", notes = "로그인한 사용자의 지난 회의 이력을 조회한다.")
    public ResponseEntity<List<ConferenceHistoryRes>> getHistoryList(@ApiIgnore Authentication authentication) {
        SsafyUserDetails userDetails = (SsafyUserDetails) authentication.getDetails();
        return ResponseEntity.ok(historyService.getHistoryList(userDetails.getUsername()));
    }
}
