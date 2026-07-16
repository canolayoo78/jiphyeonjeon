package com.ssafy.api.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.db.entity.User;

import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;
import lombok.Getter;
import lombok.Setter;

@Getter
@Setter
@ApiModel("UserResponse")
public class UserRes {
    @ApiModelProperty(name = "department")
    String department;

    @ApiModelProperty(name = "position")
    String position;

    @ApiModelProperty(name = "name")
    String name;

    @JsonProperty("user_id")
    @ApiModelProperty(name = "user_id")
    String userId;

    public static UserRes of(User user) {
        UserRes res = new UserRes();
        res.setDepartment(user.getDepartment());
        res.setPosition(user.getPosition());
        res.setName(user.getName());
        res.setUserId(user.getUserId());
        return res;
    }
}
