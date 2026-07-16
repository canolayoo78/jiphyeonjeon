package com.ssafy.api.request;

import com.fasterxml.jackson.annotation.JsonAlias;
import com.fasterxml.jackson.annotation.JsonProperty;
import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;
import lombok.Getter;
import lombok.Setter;

@Getter
@Setter
@ApiModel("UserRegisterPostRequest")
public class UserRegisterPostReq {
    @ApiModelProperty(name = "department", example = "SSAFY")
    String department;

    @ApiModelProperty(name = "position", example = "교육생")
    String position;

    @ApiModelProperty(name = "name", example = "홍길동")
    String name;

    @JsonProperty("user_id")
    @JsonAlias("id")
    @ApiModelProperty(name = "user_id", example = "ssafy_web")
    String userId;

    @ApiModelProperty(name = "password", example = "P@ssw0rd1")
    String password;

    public String getId() {
        return userId;
    }
}
